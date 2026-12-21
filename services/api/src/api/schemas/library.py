from typing import Annotated

from pydantic import BaseModel, StringConstraints


class RenameLibraryDocument(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


# -------------------------
# GET: /api/library/documents
# -------------------------
class LibraryBookmark(BaseModel):
    tgt_lang: str
    page: int
    folio: int | None = None
    last_read_at: str
    study_original: bool | None = None


class LibraryDocumentOut(BaseModel):
    bookmarks: list[LibraryBookmark]
    id: int
    title: str
    author: str | None
    src_text: str
    source_kind: str | None = None
    src_lang: str
    total_pages: int
    catalog_title: str | None = None
    catalog_author: str | None = None
    original_lang: str | None = None
    catalog_book_id: str | None = None
    cover_url: str | None = None
    cover_image_id: int | None
    last_opened_at: str | None
    latest_tgt_lang: str | None  # null if no saved translations yet

class LibraryDocumentResponse(BaseModel):
    documents: list[LibraryDocumentOut]

# -------------------------
# GET: /api/library/documents/{document_id}/translations
# -------------------------
class LibraryTranslationOut(BaseModel):
    # Preview text comes from a saved page. Progress describes the whole document in this language.
    page_translation_id: int | None
    tgt_text: str | None
    tgt_lang: str
    last_opened_at: str | None
    completion_percent: int
    current_page_number: int
    folio: int | None = None
    total_pages: int

class LibraryTranslationResponse(BaseModel):
    translations: list[LibraryTranslationOut]
