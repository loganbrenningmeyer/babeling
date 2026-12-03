from pydantic import BaseModel


class SavePageTranslationRequest(BaseModel):
    document_page_id: int
    src_lang: str
    tgt_lang: str
    translated_text: str
    # Save the reader payload with its token indices and alignment version.
    alignment_data: dict


class PageTranslationOut(BaseModel):
    id: int
    document_page_id: int
    src_lang: str
    tgt_lang: str
    translated_text: str
    alignment_data: dict
    created_at: str | None


# A null result tells the reader to translate and align the page.
class PageTranslationResponse(BaseModel):
    page_translation: PageTranslationOut | None
    refresh_personal: bool = False
