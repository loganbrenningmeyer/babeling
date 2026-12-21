"""Rank reader previews by occurrence, keeping all candidate senses available."""

import logging
import re
from functools import lru_cache
from time import perf_counter

import spacy
from binaryalign.tokenization.segmenter import NLP_LANGS
from spacy.tokens import Doc

from .arabic_lookup import MARKS

POS = {
    "ADJ": {"adj"},
    "ADV": {"adv"},
    "NOUN": {"noun"},
    "PROPN": {"name", "propn"},
    "VERB": {"verb"},
    "AUX": {"verb", "aux"},
    "ADP": {"prep", "adp", "postp"},
    "DET": {"det", "article"},
    "PRON": {"pron"},
    "NUM": {"num"},
    "INTJ": {"intj"},
    "CCONJ": {"conj", "cconj"},
    "SCONJ": {"conj", "sconj"},
    "PART": {"particle", "part"},
}
UNCOMMON = {"rare", "obsolete", "archaic", "dated", "historical"}
CONTENT = {"NOUN", "VERB", "ADJ", "ADV", "PROPN"}


@lru_cache(maxsize=len(NLP_LANGS))
def _pipeline(language):
    try:
        return spacy.load(NLP_LANGS[language], exclude=["ner"])
    except OSError:
        return None


def preload_pipelines(*, enabled=None):
    """Populate the same per-process cache used by reader previews."""
    logger = logging.getLogger(__name__)
    start = perf_counter()
    loaded = 0
    for language in NLP_LANGS:
        if enabled is not None and not enabled(language):
            continue
        try:
            if _pipeline(language) is None:
                logger.warning("Dictionary model unavailable for %s", language)
            else:
                loaded += 1
        except Exception:
            # An optional model failure must not prevent unrelated API routes
            # from starting. Unexpected load errors remain retryable.
            logger.exception("Could not preload dictionary model for %s", language)
    return loaded, perf_counter() - start


def tag(language, words, spaces):
    """Preserve page indices, even when the tokenizer would split a contraction."""
    if language == "ja":
        from .japanese_lookup import analyze
        return [a.tag for a in analyze(words, spaces)]
    if language == "ko":
        from .korean_lookup import analyze
        return [item.tag for item in analyze(words, spaces)]
    if language == "ar":
        return [("", "")] * len(words)
    nlp = _pipeline(language)
    if not words or nlp is None:
        return [("", "")] * len(words)
    doc = nlp(Doc(nlp.vocab, words=words, spaces=list(map(bool, spaces))))
    return [(t.pos_, t.lemma_.casefold(), _role(t)) for t in doc]


def _role(token):
    if "PronType=Rel" in token.morph:
        return "relative"
    if "PronType=Int" in token.morph:
        return "interrogative"
    if token.dep_ == "aux:tense":
        return "compound"
    if token.dep_.split(":")[0] == "aux":
        return "auxiliary"
    return ""


def _alternatives(gloss, language, part):
    """Short dictionary equivalents without parenthetical usage notes."""
    text = re.sub(r"\([^)]*\)", "", gloss.casefold())
    if language == "ar":
        text = MARKS.sub("", text).replace("،", ",").replace("؛", ";")
    if language == "ja":
        text = text.replace("、", ",").replace("。", "")
    items = [item.strip(" .!?") for item in re.split("[,;]", text)]
    if language == "en":
        if part == "verb":
            items = [item.removeprefix("to ") for item in items]
        if part == "noun":
            items = [re.sub(r"^(?:a|an|the) ", "", item) for item in items]
    return {item for item in items if item}


def _similar(first, second, translations):
    """Collapse only the preview. Keep qualified senses accessible in full."""
    if any(first[k] != second[k] for k in ("lemma", "pos", "gloss_lang")):
        return False
    a, b = first["gloss"], second["gloss"]
    # Different qualifiers can be precisely the distinction the learner needs.
    if re.findall(r"\([^)]*\)", a) != re.findall(r"\([^)]*\)", b):
        return False
    left, right = (_alternatives(g, first["gloss_lang"], first["pos"]) for g in (a, b))
    common = left & right
    if not common:
        return False
    if left == right:
        return True
    if first["gloss_lang"] == "en" and first["pos"] == "verb":
        # Two lists paraphrasing the same aligned verb, e.g. "to seem".
        # Account for lightly extended equivalents such as "look" / "look like".
        extended = any(
            x.startswith(y + " ") or y.startswith(x + " ")
            for x in left - common
            for y in right - common
        )
        return bool(common & translations) and (
            extended
            or len(common) >= 2
            or a.casefold().split(",")[0].split(";")[0]
            == b.casefold().split(",")[0].split(";")[0]
        )
    return False


def rank(entries, source, aligned, reference, *, include_readings=False):
    """A clear lead from contextual evidence earns a single visible meaning."""
    # Pronoun paradigms link distinct people, genders and numbers. A direct
    # pronoun entry describes the clicked form better than a linked headword.
    if any(e["pos"] == "pron" and e["direct"] for e in entries):
        entries = [e for e in entries if e["pos"] != "pron" or e["direct"]]
    pos, lemma = source[:2]
    role = source[2] if len(source) > 2 else ""
    compatible = POS.get(pos, set())
    translations = {
        value.casefold()
        for word, tag, base in aligned
        if tag in CONTENT or not tag
        for value in (word, base)
        if value
    }
    if len(aligned) > 1:
        translations.add(" ".join(word.casefold() for word, _, _ in aligned))
    # Use surface forms for grammatical words (e.g. "they"). An auxiliary
    # can also match an infinitive gloss via its aligned lemma.
    functional = {
        word.casefold() for word, tag, _ in aligned if tag in POS and tag not in CONTENT
    }
    if len(aligned) == 1:
        functional.update(base for _, tag, base in aligned if tag == "AUX" and base)
    elif translations:
        # "was going to join" supports "join", not an independent "to be".
        functional.clear()
    if reference == "ar":
        translations = {MARKS.sub("", text) for text in translations}
        translations.update(
            t[2:] for t in tuple(translations) if t.startswith("ال") and len(t) >= 5
        )
    other_pos = set().union(*(POS.get(tag, set()) for _, tag, _ in aligned))
    ranked = []
    seen = set()
    for entry in entries:
        part = entry["pos"]
        same_pos = part in compatible
        # When the predicted role conflicts, the tagger may simply echo the
        # surface word (e.g. sentence-initial Voyons classified as a name).
        same_lemma = (same_pos or not compatible) and lemma == entry["lemma"].casefold()
        # The aligned language can support a tag but cannot determine it by itself.
        grammar = 5 * same_pos + 3 * same_lemma + int(same_pos and part in other_pos)
        for ordinal, sense in enumerate(entry["senses"]):
            gloss = sense["gloss"]
            identity = (entry["lemma"], part, gloss)
            if identity in seen:
                continue
            seen.add(identity)
            if re.match(r"^Audio\b.*\(file\)", gloss, re.IGNORECASE):
                continue
            overlap = 0
            equivalents = set()
            if entry["gloss_lang"] == reference:
                equivalents = _alternatives(gloss, reference, part)
                if equivalents & (translations | functional):
                    # Allow a literal match backed by the other pane's POS to
                    # outweigh a mistagged homograph in the study sentence.
                    overlap = 6 + 3 * (part in other_pos)
                elif (
                    entry.get("arabic_surface")
                    and reference == "en"
                    and part == "verb"
                    and any(
                        t and item.startswith(t + " ")
                        for t in translations
                        for item in equivalents
                    )
                ):
                    # "write up" supports "wrote" more strongly than "cause to write".
                    overlap = 5
                elif translations & set(
                    re.findall(r"[^\W\d_]+", " ".join(equivalents))
                ):
                    overlap = 2
            # Only expand an attached conjunction or pronoun if the translation
            # independently supports this meaning. Keep the original token index.
            if entry.get("requires_alignment") and overlap < 6:
                # Multiword links can include a conjunction and a preposition.
                if part != "prep" or not any(
                    tag == "ADP" and word.casefold() in equivalents
                    for word, tag, _ in aligned
                ):
                    continue
                overlap = 6
            if entry.get("arabic_surface") and not pos:
                # Unvocalized forms can share unrelated readings. Prefer a
                # matching aligned role, then a closed-class direct entry.
                if part in other_pos:
                    overlap += 2
                if entry["direct"] and part in {"prep", "conj", "pron", "particle"}:
                    overlap += 1
            tags = sense.get("tags", [])
            uncommon = bool(UNCOMMON.intersection(tags))
            role_match = bool(role and role in tags)
            if role == "compound" and part in {"verb", "aux"}:
                # Literal "have" can also mean possession or obligation.
                overlap = 0
                role_match = "auxiliary" in tags
                if (
                    role_match
                    and reference == entry["gloss_lang"] == "en"
                    and "compound tense" in gloss.casefold()
                ):
                    overlap = 4
            evidence = grammar + overlap + 4 * role_match
            score = evidence - 3 * uncommon
            meaning = {
                "id": sense["id"],
                "lemma": entry["lemma"],
                "pos": part,
                "gloss": gloss,
                "gloss_lang": entry["gloss_lang"],
            }
            ranked.append((score, evidence, ordinal, meaning))
    if not ranked:
        return None
    # Stable ordering preserves dictionary order for tied entries and senses.
    ranked.sort(key=lambda item: (-item[0], item[2]))
    score, evidence, _, _ = ranked[0]
    clear = len(ranked) == 1 or (
        evidence >= 5 and score - ranked[1][0] >= 3 and evidence > ranked[1][1]
    )
    if not clear:
        first, second = ranked[0][3], ranked[1][3]
        clear = _similar(
            first, second, translations if first["gloss_lang"] == reference else set()
        )
    pronunciations = {
        e["form_ipa"] or (e["ipa"] if e["direct"] else None) for e in entries
    }
    result = {
        "meanings": [item[3] for item in ranked],
        "visible": 1 if clear else 2,
        "ipa": next(iter(pronunciations)) if len(pronunciations) == 1 else None,
    }
    if include_readings:
        # Several glosses of the same verb can tie. Keep every plausible
        # competitor until the aligned evidence separates the readings.
        result["reading_candidates"] = [
            meaning
            for points, support, _, meaning in ranked
            if evidence < 5 or score - points < 3 or support >= evidence
        ]
    return result
