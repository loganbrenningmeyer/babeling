import json
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from api.database.auth import get_current_clerk_user_id
from api.schemas.annotate import (
    AnnotateRequest,
    AnnotateResponse,
    AnnotateDefinitionData,
    AnnotateUsageData,
)
from babeling_nlp.define import dictionary_preview, get_definition_candidates
from babeling_nlp.utils import mark_words, extract_text_group
from api.services.annotation import generate_card


router = APIRouter(dependencies=[Depends(get_current_clerk_user_id)], prefix="/annotate", tags=["annotate"])

@router.post("")
def annotate(req: AnnotateRequest, request: Request):
    # -------------------------
    # Extract source / target sentence / paragraph
    # -------------------------
    # Both panes share these IDs, even when the reader studies the original text.
    sent_id = req.tgt.sent_ids[req.tgt_idx]
    par_id = req.tgt.par_ids[req.tgt_idx]

    src_sentence = extract_text_group(
        req.src.words, req.src.spaces, req.src.sent_ids, sent_id
    )
    src_paragraph = extract_text_group(
        req.src.words, req.src.spaces, req.src.par_ids, par_id
    )
    tgt_sentence = extract_text_group(
        req.tgt.words, req.tgt.spaces, req.tgt.sent_ids, sent_id
    )
    tgt_paragraph = extract_text_group(
        req.tgt.words, req.tgt.spaces, req.tgt.par_ids, par_id
    )

    # -------------------------
    # Mark source / target words in sentence
    # -------------------------
    src_idxs = set(req.tgt_to_src.get(req.tgt_idx, []))
    tgt_idxs = {req.tgt_idx}

    src_marked = mark_words(req.src.words, src_idxs, "SOURCE")
    partners = set(req.partner_ids) - tgt_idxs
    tgt_marked = mark_words(req.tgt.words, partners, "PARTNER")
    tgt_marked = mark_words(tgt_marked, tgt_idxs, "TARGET")

    src_marked_sent = extract_text_group(
        src_marked, req.src.spaces, req.src.sent_ids, sent_id
    )
    tgt_marked_sent = extract_text_group(
        tgt_marked, req.tgt.spaces, req.tgt.sent_ids, sent_id
    )

    # -------------------------
    # Get definition candidate info
    # -------------------------
    tgt_word = req.tgt.words[req.tgt_idx]
    streaming = request.headers.get("accept") == "application/x-ndjson"
    candidates = get_definition_candidates(tgt_word, req.tgt_lang, max_senses=None if streaming else 10)
    context = dict(src_sentence=src_sentence, src_paragraph=src_paragraph,
                   tgt_sentence=tgt_sentence, tgt_paragraph=tgt_paragraph)

    def complete():
        card = generate_card(
            src_lang=req.src_lang, tgt_lang=req.tgt_lang, tgt_word=tgt_word,
            candidates=[{**entry, "glosses": entry["glosses"][:10]} for entry in candidates],
            src_marked_sent=src_marked_sent, tgt_marked_sent=tgt_marked_sent,
        )
        return AnnotateResponse(
            definition=AnnotateDefinitionData(**card["definition"], **context),
            usage=AnnotateUsageData(**card["usage"]),
        )

    if not streaming:
        return complete()

    def events():
        preview = dictionary_preview(candidates, req.src_lang)
        if preview:
            yield json.dumps({"preview": {"form": tgt_word, **preview, **context,
                                          "ipa_form": "", "ipa_lemma": ""}}) + "\n"
        try:
            yield complete().model_dump_json() + "\n"
        except Exception:
            logging.getLogger(__name__).exception("Reader annotation failed")
            yield json.dumps({"error": "Could not complete the annotation"}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
