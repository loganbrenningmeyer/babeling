"""Run the same sentence-pair inference locally and inside the Modal worker."""

import os
from functools import cache
from pathlib import Path
from threading import Lock

from babeling_nlp.align import Aligner

from api.schemas.align import AlignRequest, ModelAlignment
from api.services.segmenter import get_segmenter


def score_page(aligner: Aligner, req: AlignRequest) -> ModelAlignment:
    # Only these directly evaluated pairs improved both exact taps and link F1.
    options = {}
    pair = {req.src_lang, req.tgt_lang}
    if "ja" in pair and pair.intersection({"en", "ar"}) and aligner.binaryalign.reader is not None:
        options["student_blocks"] = True
    result = aligner.align(
        **options,
        paragraphs=req.paragraphs,
        src_segmenter=get_segmenter(req.src_lang),
        tgt_segmenter=get_segmenter(req.tgt_lang),
        threshold=aligner.reader_threshold,
        selective_reverse=req.selective_reverse,
    )
    model = ModelAlignment.model_validate(result, from_attributes=True)
    if getattr(getattr(aligner, "binaryalign", None), "reader", None) is not None:
        from binaryalign.inference.reader import READER_ID
        model.reader_model = READER_ID
    return model


@cache
def _local_aligner(*, local_pilot: bool = False) -> Aligner:
    root = Path(__file__).resolve().parents[5]
    student = root / "artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt"
    checkpoint = student if local_pilot else os.environ.get("BINARYALIGN_CKPT_PATH", student)
    return Aligner(
        model_name="microsoft/mdeberta-v3-base", ckpt_path=str(checkpoint),
        reader_mode="pilot-06" if local_pilot else None,
    )


_local_model_lock = Lock()


def align_locally(req: AlignRequest, *, local_pilot: bool = False) -> ModelAlignment:
    # Multiple reader tabs share one checkpoint and tokenizer in this API process.
    with _local_model_lock:
        aligner = _local_aligner(local_pilot=True) if local_pilot else _local_aligner()
        return score_page(aligner, req)
