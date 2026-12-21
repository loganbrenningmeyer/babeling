from pydantic import BaseModel


# -------------------------
# POST: /api/documents
# -- Save raw text as document to database
# -------------------------
class DocumentTextSaveRequest(BaseModel):
    title: str
    src_lang: str
    text: str


# -------------------------
# GET: /api/documents
# -- Load document from database
# -------------------------
class DocumentImageOut(BaseModel):
    id: int
    media_type: str | None
    byte_length: int


class DocumentPageBlockOut(BaseModel):
    id: int
    block_index: int    
    display: dict | None = None
    block_type: str     # "text" | "image"
    tag: str | None
    text: str | None
    document_image_id: int | None
    alt: str | None


class DocumentSectionOut(BaseModel):
    id: int
    title: str  
    depth: int
    parent_section_id: int | None
    order_index: int
    first_page_number: int
    last_page_number: int


class DocumentPageOut(BaseModel):
    pdf_layout_id: int | None = None
    id: int
    page_number: int
    src_text: str
    section_id: int | None
    # page_number is one-based across the document / this index is relative to the section.
    section_page_index: int | None
    blocks: list[DocumentPageBlockOut]


# A null override lets the reader choose its default study direction.
class DocumentStudyDirection(BaseModel):
    tgt_lang: str | None = None
    study_original: bool | None


class DocumentLoadResponse(BaseModel):
    reading_view: dict | None = None
    study_directions: dict[str, bool] | None = None
    study_original: bool | None
    document_id: int
    title: str
    author: str | None
    source_kind: str
    catalog_book_id: str | None = None
    original_lang: str | None = None
    cover_url: str | None = None
    cover_image_id: int | None
    src_lang: str
    tgt_lang: str | None
    total_pages: int
    pages: list[DocumentPageOut]
    sections: list[DocumentSectionOut]
    images: list[DocumentImageOut]


class DocumentSaveResponse(BaseModel):
    document_id: int
    reader: DocumentLoadResponse
