import json
import sqlite3
from contextlib import closing
from functools import cache
from babeling_nlp import define, korean_lookup, preview_ranking
from api.errors import safe_error
from api.languages_generated import MORPHOLOGY_LANGS
from api.routes.reading_languages import check_pair

from babeling_nlp.define import (
    dictionary_preview,
    get_definition_candidates,
    model_candidates,
    reader_word,
    selection_candidates,
)
from babeling_nlp.utils import extract_text_group, mark_words
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from api.database.auth import get_current_clerk_user_id
from api.schemas.annotate import (
    AnnotateDefinitionData,
    AnnotateRequest,
    AnnotateResponse,
    AnnotateUsageData,
)
from api.services.annotation import card_events, generate_card
from babeling_nlp.learning_target import learning_target, concise_gloss, verb_focus

router = APIRouter(dependencies=[Depends(get_current_clerk_user_id)], prefix="/annotate", tags=["annotate"])


def selection(req: AnnotateRequest) -> list[int]:
    ids = sorted(set(req.selection_ids or [req.tgt_idx]))
    if req.tgt_idx not in ids or any(i < 0 or i >= len(req.tgt.words) for i in ids):
        raise HTTPException(422, "Invalid selection")
    if len(ids) > 1:
        links = set(req.tgt_to_src.get(req.tgt_idx, []))
        if not links or any(req.tgt.sent_ids[i] != req.tgt.sent_ids[req.tgt_idx]
                            or set(req.tgt_to_src.get(i, [])) != links for i in ids):
            raise HTTPException(422, "Selection must share a sentence and alignment")
    return ids


def selection_form(tgt, ids: list[int]) -> str:
    form = tgt.words[ids[0]]
    for prev, i in zip(ids, ids[1:]):
        form += (tgt.spaces[prev] if i == prev + 1 else " … ") + tgt.words[i]
    return form


def morphology_candidates(req, ids, form):
    lang = req.tgt_lang
    tags = preview_ranking.tag(lang, req.tgt.words, req.tgt.spaces)
    with closing(sqlite3.connect(define.DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        cur = db.cursor()

        @cache
        def fetch(key):
            return define.lookup_candidates(cur, key, lang, 10, reference=req.src_lang)

        result = list(fetch(form)) if len(ids) > 1 else []
        for i in ids[:8]:
            word = reader_word(req.tgt.words[i], lang)
            for entry in korean_lookup.candidates(fetch, word, lang, tags[i]):
                if len(ids) > 1:
                    entry = dict(entry, direct=False, form_ipa=None)
                if entry not in result:
                    result.append(entry)
        return result


@router.post("")
def annotate(req: AnnotateRequest, request: Request):
    # -------------------------
    # Extract source / target sentence / paragraph
    # -------------------------
    # Both panes share these IDs, even when the reader studies the original text.
    check_pair(req.tgt_lang, req.src_lang)
    selection_ids = selection(req)
    ids = selection_ids
    whole = req.dictionary_first and req.whole_expression and len(ids) > 1
    if req.dictionary_first and not whole and len(ids) == 2 and ids[1] == ids[0] + 1:
        focus = verb_focus([req.tgt.words[i] for i in ids], req.tgt_lang)
        if focus is not None:
            ids = [ids[focus]]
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
    tgt_idxs = set(ids)

    src_marked = mark_words(req.src.words, src_idxs, "SOURCE")
    partners = (set(req.partner_ids) | set(selection_ids)) - tgt_idxs
    tgt_marked = mark_words(req.tgt.words, partners, "PARTNER")
    tgt_marked = mark_words(tgt_marked, tgt_idxs, "TARGET")
    tgt_word = selection_form(req.tgt, ids)
    if req.dictionary_first and len(ids) == 1:
        tgt_word = reader_word(tgt_word, req.tgt_lang)
        if tgt_word != req.tgt.words[ids[0]]:
            tgt_marked[ids[0]] = f"-<TARGET>{tgt_word}</TARGET>"

    src_marked_sent = extract_text_group(
        src_marked, req.src.spaces, req.src.sent_ids, sent_id
    )
    tgt_marked_sent = extract_text_group(
        tgt_marked, req.tgt.spaces, req.tgt.sent_ids, sent_id
    )

    # -------------------------
    # Get definition candidate info
    # -------------------------
    streaming = request.headers.get("accept") == "application/x-ndjson"
    def spelling(word):
        return word.replace("’", "'") if req.dictionary_first else word

    negative_pair = (
        req.dictionary_first and req.tgt_lang == "fr" and len(ids) == 2
        and spelling(req.tgt.words[ids[0]]).casefold() in {"ne", "n'"}
        and req.tgt.words[ids[1]].casefold() == "pas"
    )
    if not {req.src_lang, req.tgt_lang}.isdisjoint(MORPHOLOGY_LANGS):
        candidates = morphology_candidates(req, ids, tgt_word)
    elif negative_pair:
        candidates = get_definition_candidates("ne ... pas", "fr")
    elif whole:
        candidates = get_definition_candidates(spelling(tgt_word), req.tgt_lang)
    elif len(ids) > 1:
        words = [req.tgt.words[i] for i in ids]
        if req.dictionary_first:
            words = [spelling(reader_word(word, req.tgt_lang)) for word in words]
        candidates = selection_candidates(spelling(tgt_word), words, req.tgt_lang)
    else:
        candidates = get_definition_candidates(spelling(tgt_word), req.tgt_lang, max_senses=None if streaming else 10)
    if "ar" in (req.src_lang, req.tgt_lang):
        # Use only the requested gloss edition. A missing sense falls back to
        # the marked sentences, never an unrelated translation or guessed stem.
        candidates = [c for c in candidates if c["gloss_lang"] == req.src_lang]
    context = {"src_sentence": src_sentence, "src_paragraph": src_paragraph,
                   "tgt_sentence": tgt_sentence, "tgt_paragraph": tgt_paragraph}

    args = {
        "src_lang": req.src_lang, "tgt_lang": req.tgt_lang, "tgt_word": tgt_word,
        "candidates": model_candidates(candidates, req.src_lang) if candidates else [],
        "src_marked_sent": src_marked_sent, "tgt_marked_sent": tgt_marked_sent,
    }

    if req.dictionary_first:
        args["dictionary_first"] = True

    def complete(card):
        definition = dict(card["definition"])
        if req.dictionary_first:
            definition["gloss"] = concise_gloss(definition, candidates, req.tgt_lang, req.src_lang)
            if negative_pair:
                if definition["lemma"] not in {"ne ... pas", "ne … pas"}:
                    definition.update(sense_key=None, ipa_lemma="")
                definition.update(lemma="ne … pas", pos_lemma="adv")
            elif ids != selection_ids:
                definition.update(learning_index=ids[0], learning_ipa=definition["ipa_form"])
            elif whole:
                # Never turn an explicit expression save into a component card.
                if not any(c["lemma"] == definition["lemma"] and c["pos"] == definition["pos_lemma"]
                           for c in candidates):
                    definition.update(lemma=tgt_word, pos_lemma="phrase", sense_key=None, ipa_lemma="")
            elif len(ids) > 1:
                focus = learning_target(
                    [req.tgt.words[i] for i in ids], req.tgt_lang, definition["lemma"],
                    definition["pos_lemma"], card.get("learning_form", ""),
                )
                if focus is not None:
                    offset, ipa = focus
                    definition.update(learning_index=ids[offset], learning_ipa=ipa)
        return AnnotateResponse(
            definition=AnnotateDefinitionData(**definition, **context),
            usage=AnnotateUsageData(**card["usage"]),
        )

    if not streaming:
        return complete(generate_card(**args))

    def events():
        preview = dictionary_preview(candidates, req.src_lang) if candidates and len(ids) == 1 else None
        if preview:
            yield json.dumps({"preview": {"form": tgt_word, **preview, **context,
                                          "ipa_form": "", "ipa_lemma": ""}}) + "\n"
        try:
            for event in card_events(**args):
                if "preview" in event:
                    yield json.dumps({**event, "preview": {**event["preview"], **context}}) + "\n"
                else:
                    yield complete(event).model_dump_json() + "\n"
        except Exception as exc:
            yield json.dumps(safe_error("annotation", exc)) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
