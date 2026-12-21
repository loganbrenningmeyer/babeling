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
    cards = {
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
    for i, entry in cards["ar"]["words"].items():
        if entry and (sound := entry.get("pronunciation")):
            key = clip_key(ar.words[i], sound)
            if (SAMPLES.parents[4] / "work/arabic-audio" / (key + ".mp3")).is_file():
                sound["demoClip"] = key
    return cards


def clip_key(word, sound):
    """Use the lab's exact request hash. Unauthenticated demos never call TTS."""
    import hashlib
    import json

    from api.config import SPEECHIFY_VOICES

    from .pronounce import arabic_payloads

    _, payload = next(
        arabic_payloads(
            word, sound["vocalized"], sound["ipa"], *SPEECHIFY_VOICES["ar"], "simba-3.5"
        )
    )
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]
