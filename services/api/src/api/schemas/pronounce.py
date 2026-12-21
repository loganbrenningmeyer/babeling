from pydantic import BaseModel


class PronounceRequest(BaseModel):
    text: str
    # The API selects the voice from the study language.
    tgt_lang: str
    include_word_timings: bool = False
    headword: bool = False
