from pydantic import BaseModel, Field


class PronounceRequest(BaseModel):
    text: str
    # The API selects the voice from the study language.
    tgt_lang: str
    include_word_timings: bool = False
    arabic_source: int | None = Field(default=None, ge=0, le=2147483647, strict=True)
    headword: bool = False
