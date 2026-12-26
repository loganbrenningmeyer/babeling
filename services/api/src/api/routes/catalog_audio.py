"""Recorded speech for catalog pages. 422 means the reader should use live speech."""

import base64
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.database.auth import get_current_clerk_user_id
from api.services.catalog_audio import Unavailable, speech, voices

router = APIRouter(
    dependencies=[Depends(get_current_clerk_user_id)], prefix="/catalog-audio", tags=["catalog-audio"]
)


class Selection(BaseModel):
    book: str = Field(max_length=200)
    page: int = Field(ge=1)
    lang: str = Field(max_length=8)
    scope: Literal["word", "sentence", "paragraph"]
    tokens: tuple[int, int]
    text: str = Field(max_length=20000)
    voice: str | None = Field(default=None, max_length=80)


@router.get("/{book}")
def recorded_voices(book: str) -> dict[str, list[str]]:
    return voices(book)


@router.post("")
def catalog_audio(selection: Selection):
    try:
        audio, timings = speech(selection.book, selection.page, selection.lang, selection.scope,
                                selection.tokens, selection.text, selection.voice)
    except Unavailable as reason:
        raise HTTPException(422, f"No recording: {reason}") from None
    return dict(audioContent=base64.b64encode(audio).decode(), contentType="audio/mp4", wordTimings=timings)
