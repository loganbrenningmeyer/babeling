from typing import Literal

from pydantic import BaseModel


ReaderFont = Literal["lora", "dm-sans", "georgia"]


# -------------------------
# /api/user_preferences
# -------------------------
class UserPreferencesRequest(BaseModel):
    preferred_src_lang: str | None = None
    preferred_tgt_lang: str | None = None
    preferred_ui_lang: str | None = None
    reader_font: ReaderFont = "lora"
    theme: str | None = None

class UserPreferencesResponse(BaseModel):
    preferred_src_lang: str | None
    preferred_tgt_lang: str | None
    preferred_ui_lang: str
    theme: str | None
    reader_font: ReaderFont
