"""Classify individual source claims. Keep rejected evidence for later review."""

import re

from .evidence import norm

META = {
    "table-tags",
    "inflection-template",
    "class",
    "romanization",
    "symbol",
    "abbreviation",
    "reflexive-of",
    "transliteration",
    "initialism",
}
ARTICLES = {
    "der",
    "die",
    "das",
    "dem",
    "den",
    "des",
    "ein",
    "eine",
    "eines",
    "einer",
    "einem",
    "einen",
}
HEADERS = {"fr": {"je", "j’", "j'"}, "en": {"i", "you", "we", "they"}, "es": {"yo"}}
INSTRUCTIONS = {
    "bitte hilf",
    "die konjugation dieses verbs zu ergänzen.",
    "inserisci qui voce al plurale",
    "plurale della parola",
}
PERSON = re.compile(r"(sg|pl)\. [123]\. pers\.")
JUNK = re.compile(
    r"\(\s*(?:citazioni|approfondimento|vedi anche)\s*\)|^\s*(?:see also|siehe auch|voir aussi)\s*:",
    re.IGNORECASE,
)


def classify(edition, lang, lemma, pos, f, form):
    tags = f.get("tags", ())
    pron = f.get("pronouns", ())
    if not form or form in {"-", "–", "—", "?", "(yo)"}:
        return "placeholder"
    if form in INSTRUCTIONS or "http://" in form or "https://" in form:
        return "instruction"
    if META.intersection(tags):
        return "metadata"
    if {"diminutive", "augmentative", "pejorative", "endearing"}.intersection(tags):
        return "derivative"
    if "auxiliary" in tags or "Hilfsverb" in pron:
        return "auxiliary"
    if "équiv-pour" in f.get("source", ""):
        return "counterpart"
    if "multiword-construction" in tags and (
        "+ past participle" in form or form in ("avoir", "être")
    ):
        return "template"
    if lang == "fr" and form in ("avoir", "être") and lemma != form:
        if edition == "de" and pos in ("verb", "phrase") and not tags:
            return "auxiliary"
        if lemma.startswith(form + " ") and "infinitive" in tags:
            return "fragment"
    if edition == "de":
        if pron and form in HEADERS.get(lang, ()):
            return "subject"
        if (
            lang == "fr"
            and pos == "verb"
            and form in ("hilfsverb", "plural", "singular")
        ):
            return "header"
        if lang == "de" and (form == "höflichkeitsform" or PERSON.fullmatch(form)):
            return "header"
    if lang == "de" and pos in ("noun", "name") and form in ARTICLES:
        return "article"
    if (
        lang == "en"
        and form in ("more", "most")
        and lemma not in ("many", "much", "more", "most")
    ):
        return "degree marker"
    if pos in ("pron", "det") and form in HEADERS.get(lang, ()) and form != lemma:
        if lang == "fr" and {lemma, form} <= {"je", "j'", "j’"}:
            return "variant"
        return "pronoun paradigm"
    if (
        lang == "es"
        and pos == "noun"
        and "plural" in tags
        and lemma.endswith(("a", "e", "o"))
        and form.endswith("s")
        and " " not in lemma
        and form[:-1] != lemma
        and form[:2] != lemma[:2]
    ):
        # A regular Spanish plural normally shares its stem. Other editions
        # or an independent form page may still corroborate irregular forms.
        return "conflicting plural"
    if (
        " " in lemma
        and " " not in form
        and form in lemma.split()
        and pos in ("verb", "phrase")
    ):
        return "fragment"
    if form == lemma:
        return "self"
    if "alternative" in tags or "canonical" in tags:
        return "variant"
    return "table"


NOTICE = re.compile(
    r"Définition manquante ou à compléter\. \(Ajouter\)[.…]?|definizione mancante; se vuoi, aggiungila tu",
    re.IGNORECASE,
)


def cleaned_gloss(text):
    text = text.strip()
    if "manquante" not in text.lower() and "mancante" not in text.lower():
        return text
    cleaned = NOTICE.sub("", text).strip()
    if cleaned != text and not re.search(r"\w", re.sub(r"\([^()]*\)", "", cleaned)):
        return ""
    if cleaned != text and len(cleaned.split()) == 1 and text.endswith("aggiungila tu"):
        return ""
    return cleaned


def sense_kind(s):
    if "form-of" in s.get("tags", ()) or s.get("form_of"):
        return "form_of"
    if "no-gloss" in s.get("tags", ()):
        return "empty"
    path = s.get("glosses") or []
    if not path or not path[-1].strip():
        return "empty"
    if (
        path[-1]
        .strip()
        .casefold()
        .startswith(
            (
                "définition manquante",
                "definizione mancante",
                "definición pendiente",
                "definición faltante",
                "please add a definition",
                "definition missing",
            )
        )
    ):
        return "missing definition"
    if not cleaned_gloss(path[-1]):
        return "missing definition"
    if JUNK.search(path[-1]):
        return "artifact"
    return "definition"


def choose_ipa(values):
    # Preserve full variants in evidence. Never select a sound labelled for another form.
    for ipa in values:
        text = ipa.strip().strip("/[]\\").strip()
        if text and any(c.isalpha() for c in text) and not JUNK.search(text):
            return text
    return None


def claims(edition, lang, word, pos, senses, forms, sounds, record_tags=()):
    lemma = norm(word)
    definitions = []
    links = []
    seen = set()
    ipa = choose_ipa(
        s["ipa"]
        for s in sounds
        if s.get("ipa") and (not s.get("form") or s["form"] == word)
    )
    for index, s in enumerate(senses):
        kind = sense_kind(s)
        if kind == "form_of":
            for target in s.get("form_of", []):
                base = norm(target.get("word") or "")
                if not base:
                    continue
                reason = "self" if base == lemma else "explicit"
                if edition == "it" and lang != "it" and base != lemma:
                    reason = "foreign check"
                if (
                    lang == "fr"
                    and pos in ("pron", "det")
                    and base == "personne"
                    and any("personne du " in g.lower() for g in s.get("glosses", []))
                ):
                    reason = "grammar label"
                links.append((lemma, base, reason, -index - 1, ipa))
        elif kind == "definition":
            path = s["glosses"]
            identity = (
                tuple(path),
                tuple(s.get("tags", ())),
                tuple(x["text"] for x in s.get("examples", []) if x.get("text")),
            )
            if identity in seen:
                continue
            seen.add(identity)
            definitions.append(
                {
                    "gloss": cleaned_gloss(path[-1]),
                    "tags": list(identity[1]),
                    "examples": list(identity[2]),
                    "ordinal": index,
                }
            )
    # Even an edition without a gloss can corroborate morphology for
    # another edition. Resolution still requires a defined target.
    if definitions or any(sense_kind(s) == "missing definition" for s in senses):
        # A table may supply several tag sets for one spelling. Keep the
        # complete cells in evidence and index each distinct claim once.
        indexed = set()
        for i, f in enumerate(forms):
            form = norm(f.get("form") or "")
            if not form:
                continue
            reason = classify(edition, lang, lemma, pos, f, form)
            tags = f.get("tags", ())
            if reason == "table":
                if "form-of" in record_tags:
                    reason = "inflected paradigm"
                elif (
                    pos == "noun"
                    and lang == "it"
                    and (
                        (
                            "masculine" in record_tags
                            and "feminine" in tags
                            and "masculine" not in tags
                            and "feminine" not in record_tags
                        )
                        or (
                            "feminine" in record_tags
                            and "masculine" in tags
                            and "feminine" not in tags
                            and "masculine" not in record_tags
                        )
                    )
                ):
                    reason = "counterpart"
                elif pos == "intj" and not tags:
                    reason = "variant"
                elif (
                    lang == "fr"
                    and pos == "noun"
                    and " " in lemma
                    and "plural" in tags
                    and " " not in form
                    and len(form) <= 3
                ):
                    reason = "fragment"
            sound = choose_ipa([f["ipa"]] if f.get("ipa") else f.get("ipas", ()))
            key = (form, reason, sound)
            if key in indexed:
                continue
            indexed.add(key)
            links.append((form, lemma, reason, i, sound))
    return definitions, ipa, links
