"""Gate new Arabic readings while allowing saved pages to be reopened."""
from fastapi import HTTPException

from api import config


def check_arabic_pair(source: str, target: str, kind: str = "txt") -> None:
    if "ar" not in (source, target):
        return
    if not config.ARABIC_BETA:
        raise HTTPException(403, "Arabic beta is disabled")
    if kind != "txt" or source == target or source not in config.LANGS or target not in config.LANGS:
        raise HTTPException(422, "Unsupported Arabic beta document or language pair")
