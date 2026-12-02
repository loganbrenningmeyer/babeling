import logging
import sqlite3
from pathlib import Path

import requests
from babeling_nlp.align import Aligner
from babeling_nlp.define import DB_PATH
from babeling_nlp.phrase_alignment import (
    english_phrase_parser,
    fill_french_phrase_links,
    french_verb_phrases,
    reader_phrase_words,
    verb_phrases,
)
from pydantic import ValidationError

from api.config import CKPT_PATH, MODAL_ALIGN_URL
from api.schemas.align import AlignRequest, AlignResponse, ModelAlignment
from api.services.segmenter import get_segmenter

_aligner: Aligner | None = None


def get_aligner() -> Aligner:
    global _aligner
    if _aligner is None:
        _aligner = Aligner(
            model_name="microsoft/mdeberta-v3-base", ckpt_path=Path(CKPT_PATH)
        )
    return _aligner


def apply_reader_phrase_links(
    alignment: AlignResponse, src_lang: str, tgt_lang: str
) -> bool:
    if (src_lang, tgt_lang) != ("fr", "en"):
        return False
    try:
        headwords = french_verb_phrases(DB_PATH)
        french = get_segmenter("fr").nlp
        english = get_segmenter("en").nlp
    except (sqlite3.Error, OSError) as exc:
        logging.getLogger(__name__).warning(
            "French phrase highlights unavailable: %s", exc
        )
        return False
    return fill_french_phrase_links(
        alignment.src,
        alignment.tgt,
        alignment.align.src_to_tgt,
        alignment.align.tgt_to_src,
        french,
        english,
        headwords,
    )


def saved_reader_alignment(data: dict, src_lang: str, tgt_lang: str) -> dict:
    if (
        data.get("readerAlignmentVersion")
        or data.get("reader_alignment_version")
        or (src_lang, tgt_lang) != ("fr", "en")
    ):
        return data
    try:
        alignment = AlignResponse.model_validate(data)
    except ValidationError:
        # Older payloads may lack the canonical sentence maps.
        return data
    if not apply_reader_phrase_links(alignment, src_lang, tgt_lang):
        return data
    if "srcToTgt" in data["align"]:
        maps = {
            "srcToTgt": alignment.align.src_to_tgt,
            "tgtToSrc": alignment.align.tgt_to_src,
        }
    else:
        maps = alignment.align.model_dump()
    return {**data, "align": maps}


READER_ALIGNMENT_VERSION = 1


def align_reader(req: AlignRequest) -> AlignResponse:
    if MODAL_ALIGN_URL:
        response = requests.post(
            MODAL_ALIGN_URL, json=req.model_dump(), timeout=(10, 180)
        )
        response.raise_for_status()
        model = ModelAlignment.model_validate(response.json())
    else:
        raw = get_aligner().align(
            req.paragraphs,
            get_segmenter(req.src_lang),
            get_segmenter(req.tgt_lang),
            threshold=0.025,
            selective_reverse=req.selective_reverse,
        )
        model = ModelAlignment.model_validate(raw, from_attributes=True)

    result = AlignResponse(src=model.src, tgt=model.tgt, align=model.align)
    apply_reader_phrase_links(result, req.src_lang, req.tgt_lang)
    if (
        model.reverse_candidates is not None
        and req.selective_reverse
        and apply_selective_reverse(result, model.reverse_candidates, req.tgt_lang)
    ):
        result.reader_alignment_version = READER_ALIGNMENT_VERSION
    return result


def apply_selective_reverse(
    result: AlignResponse, candidates: dict[int, dict[int, bool]], target_language: str
) -> bool:
    """Fill blank target taps and report whether all dictionary checks completed."""
    inverse = result.align.tgt_to_src
    needs_phrase = {
        tap
        for tap, matches in candidates.items()
        if not inverse.get(tap) and not all(matches.values())
    }
    phrase_words = set()
    dictionary_available = True
    if needs_phrase:
        try:
            phrases = verb_phrases(DB_PATH, target_language)
            parser = (
                english_phrase_parser()
                if target_language == "en"
                else get_segmenter(target_language).nlp
            )
            phrase_words = reader_phrase_words(
                result.tgt, target_language, parser, phrases, needs_phrase
            )
        except (sqlite3.Error, OSError) as exc:
            dictionary_available = False
            logging.getLogger(__name__).warning(
                "Dictionary phrase lookup unavailable: %s", exc
            )
    for tap, matches in candidates.items():
        if inverse.get(tap):
            continue
        accepted = sorted(
            i
            for i, ranked_first in matches.items()
            if ranked_first or tap in phrase_words
        )
        if accepted:
            inverse[tap] = accepted
    return dictionary_available


def upgrade_saved_alignment(data: dict, src_lang: str, tgt_lang: str) -> dict:
    """Re-score legacy English pairs using their saved sentence boundaries."""
    if (
        "en" not in (src_lang, tgt_lang)
        or src_lang == tgt_lang
        or data.get("readerAlignmentVersion")
        or data.get("reader_alignment_version")
    ):
        return data
    try:
        saved = AlignResponse.model_validate(data)
        paragraphs = []
        # JSONB object keys may be reordered. Paragraph order follows the token stream.
        for par in dict.fromkeys(saved.src.par_ids):
            sentences = []
            for sid in saved.src.par_to_sent_ids[par]:
                pair = {"sent_id": sid}
                for side, block in (("source", saved.src), ("target", saved.tgt)):
                    pair[side] = "".join(
                        block.words[i] + block.spaces[i]
                        for i in block.sent_to_word_ids[sid]
                    ).rstrip()
                sentences.append(pair)
            paragraphs.append({"par_id": par, "sentences": sentences})
        req = AlignRequest(paragraphs=paragraphs, src_lang=src_lang, tgt_lang=tgt_lang)
        fresh = align_reader(req)
    except (
        ValidationError,
        KeyError,
        IndexError,
        OSError,
        RuntimeError,
        requests.RequestException,
    ) as exc:
        logging.getLogger(__name__).warning(
            "Saved alignment refresh unavailable: %s", exc
        )
        return data
    if not fresh.reader_alignment_version:
        return data
    for old, new in ((saved.src, fresh.src), (saved.tgt, fresh.tgt)):
        if (
            old.words != new.words
            or old.sent_ids != new.sent_ids
            or old.par_ids != new.par_ids
        ):
            return data

    # Preserve saved highlights and use the new result only for formerly blank taps.
    for old, new in (
        (saved.align.src_to_tgt, fresh.align.src_to_tgt),
        (saved.align.tgt_to_src, fresh.align.tgt_to_src),
    ):
        for i, links in new.items():
            if not old.get(i):
                old[i] = links
    if "srcToTgt" in data["align"]:
        maps = {"srcToTgt": saved.align.src_to_tgt, "tgtToSrc": saved.align.tgt_to_src}
        return {
            **data,
            "align": maps,
            "readerAlignmentVersion": fresh.reader_alignment_version,
        }
    return {
        **data,
        "align": saved.align.model_dump(),
        "reader_alignment_version": fresh.reader_alignment_version,
    }
