"""Gate new Arabic readings while allowing saved pages to be reopened."""
from fastapi import HTTPException

from api import config


def check_arabic_upload(source: str, kind: str) -> None:
    if source != "ar":
        return
    if not config.ARABIC_BETA:
        raise HTTPException(403, "Arabic beta is disabled")
    if kind not in {"txt", "epub"}:
        raise HTTPException(422, "Arabic beta accepts plain text and EPUB only")


def check_arabic_pair(source: str, target: str, kind: str = "txt") -> None:
    if "ar" not in (source, target):
        return
    check_arabic_upload("ar", kind)
    if source == target or source not in config.LANGS or target not in config.LANGS:
        raise HTTPException(422, "Unsupported Arabic beta language pair")
