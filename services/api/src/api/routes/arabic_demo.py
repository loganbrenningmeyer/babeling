"""Local beta only. Serve dictionary cards exclusively for the bundled passages."""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter

from api.schemas.align import AlignResponse

from .reader_dictionary import PreviewPage, PreviewPane, reader_preview

router = APIRouter()
SAMPLES = Path(__file__).resolve().parents[5] / "apps/web/app/preview/arabic"


@router.get("/arabic-demo/{name}")
def sample_cards(name: Literal["garden", "market", "sample"]):
    page = AlignResponse.model_validate_json((SAMPLES / f"{name}.json").read_bytes())
    ar, en = [PreviewPane(words=p.words, spaces=p.spaces) for p in (page.src, page.tgt)]
    return {
        "ar": reader_preview(
            PreviewPage(
                study=ar, translation=en, links=page.align.src_to_tgt, groups={}
            ),
            "ar",
            "en",
        ),
        "en": reader_preview(
            PreviewPage(
                study=en, translation=ar, links=page.align.tgt_to_src, groups={}
            ),
            "en",
            "ar",
        ),
    }
