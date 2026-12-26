"""Build reader highlights from model links and backfill links on saved pages."""

import logging
import sqlite3

import modal
from babeling_nlp import define
from babeling_nlp.word_links import prune_cross_links
from babeling_nlp.phrase_alignment import (
    english_phrase_parser,
    fill_phrase_links,
    reader_phrase_words,
    verb_phrases,
)
from pydantic import ValidationError

from api.languages_generated import BETA_WORKER_LANGS
from api.config import ALIGN_BACKEND, BETA_FLAGS, LOCAL_HTTPS
from api.modal_worker import ALIGN_APP, READER_MODE, READER_BETA_APP
from api.schemas.align import AlignRequest, AlignResponse, ModelAlignment
from api.services.segmenter import get_segmenter


def apply_reader_phrase_links(
    alignment: AlignResponse, src_lang: str, tgt_lang: str
) -> bool:
    """Fill missing source verb-phrase links in place / report whether any links changed."""
    try:
        headwords = verb_phrases(define.DB_PATH, src_lang)
        if not headwords:
            return False
        source_nlp = get_segmenter(src_lang).nlp
        target_nlp = get_segmenter(tgt_lang).nlp
    except (sqlite3.Error, OSError, KeyError) as exc:
        # Keep the model's links when the dictionary or a language model is unavailable.
        logging.getLogger(__name__).warning(
            "Phrase highlights unavailable for %s → %s: %s", src_lang, tgt_lang, exc
        )
        return False
    return fill_phrase_links(
        alignment.src,
        alignment.tgt,
        alignment.align.src_to_tgt,
        alignment.align.tgt_to_src,
        source_nlp,
        target_nlp,
        headwords,
    )


# 0 / missing: legacy. 1: reverse fill. 2: reciprocal links. 3: exact-match cleanup.
READER_ALIGNMENT_VERSION = 3
# Immutable wire version 4 identifies pilot-06-191-v1 complete reciprocal units.
PILOT_ALIGNMENT_VERSION = 5  # pilot-06-251-v1


def _prune_cross_links(alignment: AlignResponse) -> bool:
    return prune_cross_links(
        alignment.src, alignment.tgt, alignment.align.src_to_tgt, alignment.align.tgt_to_src
    )


def complete_reciprocal_links(alignment: AlignResponse) -> bool:
    """Mirror each existing word pair into the opposite map / report any additions."""
    forward, inverse = alignment.align.src_to_tgt, alignment.align.tgt_to_src
    changed = False
    # Either map can contain a one-way link on pages saved before version 2.
    for links, opposite in ((inverse, forward), (forward, inverse)):
        for word, partners in links.items():
            for partner in partners:
                existing = opposite.get(partner, [])
                if word not in existing:
                    opposite[partner] = sorted([*existing, word])
                    changed = True
    return changed


# -------------------------
# Upgrade saved links without running the model
# -------------------------
def _saved_payload(data: dict, alignment: AlignResponse) -> dict:
    """Replace the saved link maps / preserve the token blocks and original key format."""
    if "srcToTgt" in data["align"]:
        maps = {
            "srcToTgt": alignment.align.src_to_tgt,
            "tgtToSrc": alignment.align.tgt_to_src,
        }
        version_key = "readerAlignmentVersion"
    else:
        maps = alignment.align.model_dump()
        version_key = "reader_alignment_version"
    result = {**data, "align": maps}
    if alignment.reader_alignment_version:
        result[version_key] = alignment.reader_alignment_version
    return result


def saved_reader_alignment(data: dict, src_lang: str, tgt_lang: str) -> dict:
    """Repair older maps for display using existing links and dictionary evidence."""
    version = data.get(
        "readerAlignmentVersion", data.get("reader_alignment_version", 0)
    )
    # Leave current and future formats intact. Legacy payloads must validate first.
    if isinstance(version, int) and version >= READER_ALIGNMENT_VERSION:
        return data
    try:
        alignment = AlignResponse.model_validate(data)
    except ValidationError:
        return data
    changed = False
    if alignment.reader_alignment_version == 0:
        # Keep unversioned pages eligible for rescoring even after this repair.
        changed = apply_reader_phrase_links(alignment, src_lang, tgt_lang)
    if alignment.reader_alignment_version < 2:
        changed |= complete_reciprocal_links(alignment)
    changed |= _prune_cross_links(alignment)
    if alignment.reader_alignment_version in (1, 2):
        alignment.reader_alignment_version = READER_ALIGNMENT_VERSION
    elif not changed:
        return data
    return _saved_payload(data, alignment)


def align_reader(req: AlignRequest) -> AlignResponse:
    """Score paired sentences / return links on the token indices used by the reader."""
    # Exercise checkout tokenizers in the local signed-in reader.
    pair = {req.src_lang, req.tgt_lang}
    beta_pair = not pair.isdisjoint(BETA_WORKER_LANGS)
    local_pilot = (LOCAL_HTTPS and bool(BETA_FLAGS.keys() & pair)) or (
        beta_pair and ALIGN_BACKEND == "local"
    )
    if ALIGN_BACKEND == "modal" and not local_pilot:
        worker = modal.Cls.from_name(READER_BETA_APP if beta_pair else ALIGN_APP, "AlignService")()
        model = ModelAlignment.model_validate(worker.align.remote(req.model_dump()))
    else:
        from api.services.binaryalign_model import align_locally

        model = align_locally(req, local_pilot=local_pilot)

    expected = "pilot-06-251-v1" if local_pilot or beta_pair or READER_MODE == "pilot-06" else None
    if model.reader_model != expected:
        raise RuntimeError("Alignment worker returned an unexpected reader model")
    return reader_alignment(req, model)


def reader_alignment(req: AlignRequest, model: ModelAlignment) -> AlignResponse:
    # -------------------------
    # Fill reader highlights before returning the model's token indices
    # -------------------------
    result = AlignResponse(src=model.src, tgt=model.tgt, align=model.align)
    if model.reader_model is not None:
        if model.reader_model != "pilot-06-251-v1":
            raise ValueError("Unsupported reader model")
        result.reader_alignment_version = PILOT_ALIGNMENT_VERSION
        return result
    apply_reader_phrase_links(result, req.src_lang, req.tgt_lang)
    # Older workers may omit reverse candidates. Mark the version after a complete pass.
    if (
        model.reverse_candidates is not None
        and req.selective_reverse
        and apply_selective_reverse(result, model.reverse_candidates, req.tgt_lang)
    ):
        result.reader_alignment_version = READER_ALIGNMENT_VERSION
    _prune_cross_links(result)
    return result


def apply_selective_reverse(
    result: AlignResponse, candidates: dict[int, dict[int, bool]], target_language: str
) -> bool:
    """Fill blank target taps and report whether all dictionary checks completed."""
    inverse = result.align.tgt_to_src
    # Only lower-ranked candidates on blank taps need dictionary phrase evidence.
    needs_phrase = {
        tap
        for tap, matches in candidates.items()
        if not inverse.get(tap) and not all(matches.values())
    }
    phrase_words = set()
    dictionary_available = True
    if needs_phrase:
        try:
            phrases = verb_phrases(define.DB_PATH, target_language)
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
    # Accept a top-ranked forward match or a dictionary phrase member on each blank tap.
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
    # Keep any accepted links usable from either pane, even if the dictionary was unavailable.
    complete_reciprocal_links(result)
    return dictionary_available


# -------------------------
# Rescore saved pages using their original sentence boundaries
# -------------------------
def upgrade_saved_alignment(data: dict, src_lang: str, tgt_lang: str) -> dict:
    """Repair versioned maps from saved links, or rescore legacy sentence pairs."""
    if data.get("readerAlignmentVersion", data.get("reader_alignment_version")) in (1, 2):
        return saved_reader_alignment(data, src_lang, tgt_lang)
    # A partial legacy refresh cannot safely merge whole units into old word links.
    if READER_MODE == "pilot-06":
        return data
    # Rescore only unversioned pairs with English on one side and another language on the other.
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
        modal.exception.Error,
    ) as exc:
        # A failed refresh should still let the reader open the saved page.
        logging.getLogger(__name__).warning(
            "Saved alignment refresh unavailable: %s", exc
        )
        return data
    if fresh.reader_alignment_version != READER_ALIGNMENT_VERSION:
        return data
    # Fresh links can be reused only if the saved word / sentence / paragraph indices match.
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
    complete_reciprocal_links(saved)
    _prune_cross_links(saved)
    saved.reader_alignment_version = fresh.reader_alignment_version
    return _saved_payload(data, saved)
