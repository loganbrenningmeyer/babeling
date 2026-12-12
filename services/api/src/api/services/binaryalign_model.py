"""Run the same sentence-pair inference locally and inside the Modal worker."""

import os
from functools import cache
from pathlib import Path
from threading import Lock

from babeling_nlp.align import Aligner

from api.schemas.align import AlignRequest, ModelAlignment
from api.services.segmenter import get_segmenter


def score_page(aligner: Aligner, req: AlignRequest) -> ModelAlignment:
    result = aligner.align(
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
def _local_aligner() -> Aligner:
    root = Path(__file__).resolve().parents[4]
    checkpoint = Path(os.environ.get(
        "BINARYALIGN_CKPT_PATH",
        root / "artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt",
    ))
    return Aligner(model_name="microsoft/mdeberta-v3-base", ckpt_path=str(checkpoint))


_local_model_lock = Lock()


def align_locally(req: AlignRequest) -> ModelAlignment:
    # Multiple reader tabs share one checkpoint and tokenizer in this API process.
    with _local_model_lock:
        return score_page(_local_aligner(), req)
