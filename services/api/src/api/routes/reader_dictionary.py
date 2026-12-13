"""Authenticated V3 page previews. Uses local tagging without LLM calls."""

import sqlite3
from contextlib import closing
from functools import cache

from babeling_nlp import define, preview_ranking
from babeling_nlp.annotation import dictionary_sense_key
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.database.auth import get_current_clerk_user_id

router = APIRouter(
    prefix="/reader-dictionary", dependencies=[Depends(get_current_clerk_user_id)]
)
SUPPORTED = {"en", "fr", "es", "de", "it"}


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
    if lang not in SUPPORTED or reference not in SUPPORTED:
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
    study = preview_ranking.tag(lang, page.study.words, page.study.spaces)
    translation = preview_ranking.tag(
        reference, page.translation.words, page.translation.spaces
    )
    with closing(
        sqlite3.connect(define.DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        cur = db.cursor()

        @cache
        def candidates(word):
            entries = define.lookup_candidates(cur, word.replace("’", "'"), lang, 10)
            for edition in dict.fromkeys((reference, "en", lang)):
                matches = [entry for entry in entries if entry["gloss_lang"] == edition]
                if matches:
                    # Match the exact sense key returned by annotation and saved in vocabulary.
                    for entry in matches:
                        for sense in entry["senses"]:
                            sense["id"] = dictionary_sense_key(
                                lang, entry["lemma"], entry["pos"], sense
                            )
                    return matches
            return []

        def preview(i, form, tag):
            aligned = [
                (page.translation.words[j], *translation[j][:2])
                for j in sorted(page.links.get(i, []))
            ]
            return preview_ranking.rank(candidates(form), tag, aligned, reference)

        return {
            "words": {
                i: preview(i, word, study[i])
                for i, word in enumerate(page.study.words)
                if any(c.isalpha() for c in word)
            },
            # A component's grammatical role does not describe the entire expression.
            "groups": {
                i: preview(i, form, ("", "")) for i, form in page.groups.items()
            },
        }
