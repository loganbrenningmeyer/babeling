"""Gate new personal readings. Existing readings can still be reopened."""

from fastapi import HTTPException

from api import config
from api.languages_generated import IMPORT_KINDS


# Catalog membership can change independently of beta and PDF support.
_RESTRICTED = frozenset(
    code
    for code, kinds in IMPORT_KINDS.items()
    if code in config.BETA_FLAGS or "pdf" not in kinds
)


def check_upload(source: str, kind: str) -> None:
    if source not in _RESTRICTED:
        return
    if not config.language_enabled(source):
        raise HTTPException(403, f"{config.LANGS[source]} beta is disabled")
    if kind not in IMPORT_KINDS[source]:
        raise HTTPException(
            422, f"{config.LANGS[source]} beta accepts plain text and EPUB only"
        )


def check_pair(source: str, target: str, kind: str = "txt") -> None:
    if not _RESTRICTED.intersection((source, target)):
        return
    for lang in (source, target):
        check_upload(lang, kind)
    if source == target or source not in config.LANGS or target not in config.LANGS:
        raise HTTPException(422, "Unsupported reading language pair")
