"""Authenticated V3 page previews. Uses local tagging without LLM calls."""

import sqlite3
from contextlib import closing
from functools import cache

from babeling_nlp import arabic_lookup, arabic_pronunciation, define, japanese_lookup, korean_lookup, preview_ranking
from babeling_nlp.annotation import dictionary_sense_key
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.database.auth import get_current_clerk_user_id
from api.config import BETA_FLAGS
from api.languages_generated import MORPHOLOGY_LANGS, SEGMENTERS
from api.routes.reading_languages import check_pair

router = APIRouter(
    prefix="/reader-dictionary", dependencies=[Depends(get_current_clerk_user_id)]
)
SUPPORTED = {code for code, engine in SEGMENTERS.items() if engine == "spacy"}


class PreviewPane(BaseModel):
    words: list[str]
    spaces: list[str]


class PreviewPage(BaseModel):
    study: PreviewPane
    translation: PreviewPane
    links: dict[int, list[int]]
    groups: dict[int, str]


@router.post("")
def reader_preview(page: PreviewPage, lang: str, reference: str):
    """Look up each spelling once, then rank each occurrence in context."""
    if {lang, reference} & BETA_FLAGS.keys():
        check_pair(lang, reference)
    elif lang not in SUPPORTED or reference not in SUPPORTED:
        raise HTTPException(422, "Unsupported language")
    for pane in (page.study, page.translation):
        if (
            len(pane.words) != len(pane.spaces)
            or len(pane.words) > 4096
            or any(not w or len(w) > 512 for w in pane.words)
        ):
            raise HTTPException(422, "Invalid preview tokens")
    if any(
        not 0 <= i < len(page.study.words) or len(form) > 512
        for i, form in page.groups.items()
    ):
        raise HTTPException(422, "Invalid preview group")
    if any(
        not 0 <= j < len(page.translation.words)
        for ids in page.links.values()
        for j in ids
    ):
        raise HTTPException(422, "Invalid preview alignment")

    if sum(len(ids) for ids in page.links.values()) > 32768 or any(
        i < 0 or i >= len(page.study.words) or len(ids) > 256
        for i, ids in page.links.items()
    ):
        raise HTTPException(422, "Invalid preview links")
    morphology_pair = not {lang, reference}.isdisjoint(MORPHOLOGY_LANGS)
    morphology = {}
    if lang == "ja":
        analyses = japanese_lookup.analyze(page.study.words, page.study.spaces)
        study = [a.tag for a in analyses]
        morphology = {i: {"lemma": a.lemma, "reading": a.reading, "parts": []}
                      for i,a in enumerate(analyses) if a.lemma}
    elif lang == "ko":
        analyses = korean_lookup.analyze(page.study.words, page.study.spaces)
        study = [item.tag for item in analyses]
        morphology = {i: {"lemma": item.lemma, "parts": item.parts}
                      for i, item in enumerate(analyses) if item.lemma}
    else:
        study = preview_ranking.tag(lang, page.study.words, page.study.spaces)
        if lang in MORPHOLOGY_LANGS:
            # spaCy analyzes the supplied tokens without changing reader indices.
            morphology = {
                i: {"lemma": tag[1], "parts": []}
                for i, tag in enumerate(study)
                if tag[1] and any(c.isalpha() for c in page.study.words[i])
            }
    translation = preview_ranking.tag(
        reference, page.translation.words, page.translation.spaces
    )
    with closing(
        sqlite3.connect(define.DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        cur = db.cursor()
        with_audio = lang == "ar" and arabic_pronunciation.has_readings(db)

        @cache
        def reading(word, source):
            return arabic_pronunciation.reading(db, word, source)

        @cache
        def candidates(word):
            entries = define.lookup_candidates(
                cur, word.replace("’", "'"), lang, 10,
                reference=reference if morphology_pair else None,
            )
            # Leave missing translations to the contextual explanation. Native
            # entries still supply the annotation model with pronunciation evidence.
            matches = [entry for entry in entries if entry["gloss_lang"] == reference]
            for entry in matches:
                for sense in entry["senses"]:
                    sense["id"] = dictionary_sense_key(
                        lang, entry["lemma"], entry["pos"], sense
                    )
            return matches

        def preview(i, form, tag):
            aligned = [
                (page.translation.words[j], *translation[j][:2])
                for j in sorted(page.links.get(i, []))
            ]
            entries = (korean_lookup.candidates(candidates, form, lang, tag)
                       if morphology_pair else candidates(form))
            if lang == "es" and form.casefold() == "íbase":
                # Historical enclisis (se iba). Preserve the single reader token
                # and never expose the infinitive's pronunciation as the surface form.
                tag = ("VERB", "ir", "")
                entries = [
                    dict(e, direct=False, form_ipa=None)
                    for e in candidates("irse") if e["pos"] == "verb" and e["lemma"] in ("ir", "irse")
                ] or [dict(e, direct=False, form_ipa=None) for e in candidates("iba") if e["lemma"] == "ir"]
            if lang == "ar" and not morphology_pair:
                keys = list(arabic_lookup.keys(form))
                entries = [
                    dict(e, arabic_surface=True) for k in keys for e in candidates(k)
                ]
                if aligned:
                    for stem in dict.fromkeys(arabic_lookup.stems(form)):
                        if stem not in keys:
                            entries.extend(
                                dict(e, requires_alignment=True)
                                for e in candidates(stem)
                            )
            elif reference == "ar" and tag[0] and not morphology_pair:
                # Sparse Arabic-edition entries may only cover an unrelated
                # homograph (noun "saw" for the past tense of "see").
                compatible = preview_ranking.POS.get(tag[0])
                if tag[1] and tag[1] != form.casefold():
                    entries = entries + candidates(tag[1])
                if compatible:
                    entries = [
                        e
                        for e in entries
                        if e["pos"] in compatible
                        or (e["pos"] == "unknown" and tag[0] in preview_ranking.CONTENT)
                    ]
            result = preview_ranking.rank(
                entries, tag, aligned, reference, include_readings=with_audio
            )
            if lang == "ar" and result:
                choices = result.pop("reading_candidates", [])
                sound = (
                    arabic_pronunciation.select_reading(reading, form, choices)
                    if with_audio
                    else None
                )
                result["pronunciation"] = sound
                result["ipa"] = sound["ipa"] if sound else None
            return result

        return {
            **({"morphology": morphology} if lang in MORPHOLOGY_LANGS else {}),
            "words": {
                i: preview(i, define.reader_word(word, lang), study[i])
                for i, word in enumerate(page.study.words)
                if any(c.isalpha() for c in word)
            },
            # A component's grammatical role does not describe the entire expression.
            "groups": {
                i: preview(i, form, ("", "")) for i, form in page.groups.items()
            },
        }
