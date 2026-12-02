from pydantic import BaseModel
from fastapi.responses import Response


class PronounceRequest(BaseModel):
    text: str
    # The API selects the voice from the study language.
    tgt_lang: str
