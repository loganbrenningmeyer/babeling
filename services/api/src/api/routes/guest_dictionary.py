"""Signed-out dictionary lookup for published catalog pages. No LLM calls.

Callers name a published page. They cannot submit text to be tagged, and each
distinct page is analyzed once per process.
"""

import json
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from api.database.db import get_db
from api.routes.catalog import published_page
from api.routes.reader_dictionary import PreviewPage, reader_preview
from api.schemas.align import AlignDomainDataPayload, AlignResponse

router = APIRouter(prefix="/catalog", tags=["catalog"])


def reader_alignment(data: dict) -> AlignResponse:
    """Published pages may carry display extras, such as `originalWords`."""
    pane_keys = {f.serialization_alias or name for name, f in AlignDomainDataPayload.model_fields.items()}
    panes = {side: {k: v for k, v in data[side].items() if k in pane_keys} for side in ("src", "tgt")}
    return AlignResponse.model_validate({**data, **panes})


def study_selection(page: AlignResponse, swapped: bool, index: int):
    """Mirror `studySelection` in the reader's lib/readerUnit.ts."""
    study = page.src if swapped else page.tgt
    links = page.align.src_to_tgt if swapped else page.align.tgt_to_src
    opposite = page.align.tgt_to_src if swapped else page.align.src_to_tgt
    members = [index]
    if page.reader_alignment_version in (4, 5) and links.get(index):
        unit = opposite.get(links[index][0], [])
        if index in unit:
            members = sorted(set(unit))
    expected = links.get(index, [])
    same = all(
        study.sent_ids[i] == study.sent_ids[index]
        and len(links.get(i, [])) == len(expected)
        and set(expected) <= set(links.get(i, []))
        for i in members
    )
    ids = members if same else [index]
    form = ""
    for position, i in enumerate(ids):
        if position:
            previous = ids[position - 1]
            form += study.spaces[previous] if previous + 1 == i else " … "
        form += study.words[i]
    return ids, form


def dictionary_request(page: AlignResponse, swapped: bool) -> PreviewPage:
    study, translation = (page.src, page.tgt) if swapped else (page.tgt, page.src)
    groups = {}
    for i, word in enumerate(study.words):
        if not any(c.isalpha() for c in word):
            continue
        ids, form = study_selection(page, swapped, i)
        if len(ids) > 1 and len(form) <= 512:
            groups[ids[0]] = form
    return PreviewPage(
        study={"words": study.words, "spaces": study.spaces},
        translation={"words": translation.words, "spaces": translation.spaces},
        links=page.align.src_to_tgt if swapped else page.align.tgt_to_src,
        groups=groups,
    )


@lru_cache(maxsize=256)
def _lookup(request: str, lang: str, reference: str) -> str:
    # Keyed by page content, so a republished page is analyzed again.
    page = PreviewPage.model_validate_json(request)
    return json.dumps(reader_preview(page, lang, reference), ensure_ascii=False)


@router.get("/{book_id}/pages/{page}/dictionary")
def guest_dictionary(book_id: str, page: int, reading: str, reference: str,
                     swapped: bool = True, db: Session = Depends(get_db)):
    """`swapped` means the reading (original) side is the one being studied."""
    published = published_page(book_id, page, reading, reference, db, None)
    if not published["alignment"]:
        raise HTTPException(404, "This page has no dictionary yet")
    alignment = reader_alignment(published["alignment"])
    lang, help_lang = (reading, reference) if swapped else (reference, reading)
    body = _lookup(dictionary_request(alignment, swapped).model_dump_json(), lang, help_lang)
    return Response(body, media_type="application/json",
                    headers={"Cache-Control": "public, max-age=300"})
