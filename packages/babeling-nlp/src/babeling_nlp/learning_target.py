"""Resolve a study target against original reader tokens without retokenizing."""
from functools import lru_cache

from babeling_nlp import define
from babeling_nlp.annotation import dictionary_sense_key


def concise_gloss(definition, candidates, language, reference):
    """Reuse a short, verified reference-language gloss, otherwise keep the model's."""
    key = definition.get("sense_key")
    if key:
        for entry in candidates:
            if entry["gloss_lang"] != reference or entry["lemma"] != definition["lemma"] or entry["pos"] != definition["pos_lemma"]:
                continue
            for sense in entry["senses"]:
                if dictionary_sense_key(language, entry["lemma"], entry["pos"], sense) == key:
                    gloss = sense["gloss"].strip()
                    if gloss and len(gloss) <= 80 and not gloss.startswith("Audio "):
                        return gloss
    return definition["gloss"]


@lru_cache(maxsize=4096)
def _forms(path, language, word):
    # Include the dictionary path in the cache identity for local builds.
    return tuple(
        (entry["lemma"].casefold(), entry["pos"], entry["ipa"] if entry["direct"] else entry["form_ipa"])
        for entry in define.get_definition_candidates(word, language, max_senses=1)
    )


def learning_target(words, language, lemma, pos, requested=None):
    """Return a component index and IPA, or keep the whole selection.

    An empty request explicitly means 'whole expression'. None is reserved for
    pre-existing saves where we can infer only an unambiguous inflected verb.
    """
    if len(words) < 2 or not lemma or requested == "" or any(c.isspace() for c in lemma):
        return None
    if requested is None and pos != "verb":
        return None
    if requested is not None and words.count(requested) != 1:
        return None
    key = lemma.casefold().replace("’", "'")
    if language in {"ko", "ja"}:
        from . import japanese_lookup, korean_lookup
        analyze = japanese_lookup.analyze if language == "ja" else korean_lookup.analyze
        analyses = analyze(words, [" "] * len(words))
        matches = [i for i, item in enumerate(analyses)
                   if item.lemma == key and (requested is None or requested == words[i])]
        return (matches[0], None) if len(matches) == 1 else None
    matches = []
    for i, word in enumerate(words):
        if requested is not None and word != requested:
            continue
        forms = _forms(define.DB_PATH.resolve(), language, word.replace("’", "'"))
        readings = {ipa for base, part, ipa in forms if base.replace("’", "'") == key and part == pos}
        if readings:
            ipa = next(iter(readings)) if len(readings) == 1 else None
            matches.append((i, f"/{ipa.strip('/')}/" if ipa and define.is_valid_ipa(ipa) else None))
    return matches[0] if len(matches) == 1 else None


def verb_pair(words, language):
    """Only the verb carries the lexical meaning in these French pairs."""
    if language != "fr" or len(words) != 2:
        return False
    lead = words[0].casefold().replace("’", "'")
    if lead not in {"ne", "n'", "j'", "je", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles"}:
        return False
    if words[1].casefold() in {"pas", "rien", "plus", "jamais", "personne", "aucun", "que", "guère"}:
        return False
    return True


def verb_focus(words, language):
    if not verb_pair(words, language):
        return None
    analyses = _forms(define.DB_PATH.resolve(), language, words[1].replace("’", "'"))
    return 1 if any(part == "verb" for _, part, _ in analyses) else None
