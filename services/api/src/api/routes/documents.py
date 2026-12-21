import base64
import hashlib
import json
import pymupdf
import logging
from collections import defaultdict, OrderedDict
from pathlib import Path
from fastapi import (
    APIRouter, 
    Depends, 
    File, 
    Form, 
    HTTPException, 
    Response, 
    UploadFile, 
)
from sqlalchemy import select, func, and_, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, defer
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from api.services.catalog_payloads import catalog_image
from api.services.catalog_storage import saved_bucket_document
from api.database.models.catalog import reader_catalog_editions
from api.database.db import get_db
from api.auth.users import get_current_app_user
from api.database.models import (
    AppUser,
    CatalogBook,
    CatalogEdition,
    Document, 
    DocumentImage,
    DocumentPage, 
    DocumentPageBlock,
    DocumentSection,
    PageTranslation,
    UserDocuments,
)
from api.services.epub_navigation import reader_sections
from api.services.segmenter import get_segmenter
from api.schemas.documents import (
    DocumentStudyDirection,
    DocumentImageOut,
    DocumentLoadResponse, 
    DocumentPageOut,
    DocumentPageBlockOut,
    DocumentSaveResponse, 
    DocumentTextSaveRequest,
)
from api.utils import strip_control_chars

from api.parsing.epub import EpubDocument, EpubImage, EpubParser, EpubPage
from api.parsing.pdf.preview import render_geometry
from api.parsing.pdf import PdfDocument, PdfParser, PdfPage


router = APIRouter(prefix="/documents", tags=["documents"])
logger = logging.getLogger(__name__)
EPUB_DISPLAY_VERSION = 2


def _normalize_text_for_hash(text: str) -> str:
    # Normalize imported line endings / control characters before checking for duplicates.
    return (strip_control_chars(text) or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pdf_import_hash(contents: bytes, version: int = 7, *, src_lang: str | None = None) -> str:
    # Scope the file cache to this layout version. Re-importing a legacy PDF
    # can create corrected pages without invalidating its saved alignments.
    digest = hashlib.sha256(f"babeling:pdf:paragraphs:v{version}\0".encode())
    if src_lang is not None:
        digest.update(src_lang.encode() + b"\0")
    digest.update(contents)
    return digest.hexdigest()


def _personal_hash(user_id: int, digest: str) -> str:
    # Keep the existing unique indexes while allowing independent personal imports.
    return _text_sha256(f"babeling:personal:{user_id}:{digest}")


def _library_imports(user_id: int):
    # Unscoped hashes remain readable for memberships created before private imports.
    return (select(Document).options(defer(Document.src_text))
            .join(UserDocuments, UserDocuments.document_id == Document.id)
            .where(UserDocuments.user_id == user_id)
            .with_for_update(of=(Document, UserDocuments), key_share=True))


def _get_existing_uploaded_document(
    *,
    db: Session,
    user_id: int,
    source_kind: str,
    source_file_hash: str,
    src_lang: str,
    src_text_hash: str,
) -> Document | None:
    """
    Returns an existing uploaded document that matches either the original file
    bytes or the normalized extracted source text.
    """
    return db.execute(
        _library_imports(user_id).where(
            Document.source_kind == source_kind,
            or_(
                Document.source_file_hash.in_([source_file_hash, _personal_hash(user_id, source_file_hash)]),
                and_(
                    Document.src_lang == src_lang,
                    Document.src_text_hash.in_([src_text_hash, _personal_hash(user_id, src_text_hash)]),
                ),
            ),
        )
    ).scalar_one_or_none()


def _update_document_membership(
    doc: Document,
    db: Session,
    user_id: int,
) -> int:
    """
    Checks / updates user's membership of the given document
    """
    document_id = doc.id
    db.execute(
        insert(UserDocuments)
        .values(user_id=user_id, document_id=document_id)
        .on_conflict_do_update(
            index_elements=[UserDocuments.user_id, UserDocuments.document_id],
            set_={"last_opened_at": func.now()},
        )
    )
    db.commit()
    return document_id


def _derive_ordered_sections(
    epub_doc: EpubDocument,
    epub_pages: list[EpubPage],
) -> list[dict]:
    """
    Build DocumentSection rows in true reading order
    defined by the epub_pages list

    Returns items like:
    {
      "section_key": str,
      "title": str,
      "depth": int,
      "parent_title": str | None,
      "order_index": int,
      "first_page_number": int,  # 1-indexed
      "last_page_number": int,   # 1-indexed
    }
    """
    # -- Section metadata by section key
    sec_meta_by_key = {s.key: s for s in epub_doc.sections}

    ordered_secs = OrderedDict()

    for i, page in enumerate(epub_pages):
        page_number = i + 1     # 1-indexed
        sec_key = page.section_key

        if sec_key not in ordered_secs:
            sec_meta = sec_meta_by_key.get(sec_key)

            ordered_secs[sec_key] = {
                "section_key": sec_key,
                "title": (
                    sec_meta.title
                    if sec_meta and sec_meta.title
                    else page.section_title
                ),
                "depth": sec_meta.depth if sec_meta else 0,
                "parent_title": sec_meta.parent_title if sec_meta else None,
                "parent_key": sec_meta.parent_key if sec_meta else None,
                "order_index": len(ordered_secs),
                "first_page_number": page_number,
                "last_page_number": page_number,
            }
        else:
            # -- Extend the section's range when another page belongs to it
            ordered_secs[sec_key]["last_page_number"] = page_number

    return list(ordered_secs.values())


def _save_text_document(
    *,
    text: str,
    title: str,
    src_lang: str,
    db: Session,
    user: AppUser,
) -> DocumentSaveResponse:
    """
    Splits text using `src_lang` Segmenter and saves the DocumentPages as well as
    the Document to the database
    """
    # -------------------------
    # Normalize text / dedupe text by hash
    # -------------------------
    from api.config import ARABIC_BETA
    if src_lang == "ar" and not ARABIC_BETA:
        raise HTTPException(403, "Arabic beta is disabled")
    normalized_text = _normalize_text_for_hash(text)
    text_hash = _text_sha256(normalized_text)

    find_existing = _library_imports(user.id).where(
        Document.source_kind == "txt",
        Document.src_lang == src_lang,
        Document.src_text_hash.in_([text_hash, _personal_hash(user.id, text_hash)]),
    )
    existing_doc = db.scalar(find_existing)

    try:
        # -------------------------
        # If doc exists, ensure user membership / return ID
        # -------------------------
        if existing_doc is not None:
            document_id = _update_document_membership(existing_doc, db, user.id)
            return _reader_start(db, user, document_id)
        
        # -------------------------
        # Otherwise, create Document + pages + membership
        # -------------------------
        pages = get_segmenter(src_lang).split_pages(text, max_chars=1800)
        doc = Document(
            title=title,
            source_kind="txt",
            source_filename=None,
            source_file_hash=None,
            src_text=text,
            src_text_hash=_personal_hash(user.id, text_hash),
            src_lang=src_lang,
            total_pages=len(pages),
            source_file_title=None,
            source_file_author=None,
            source_file_language=None,
            cover_image_id=None,
        )
        db.add(doc)
        try:
            db.flush()
        except IntegrityError:
            # Another upload may have committed the same normalized text since the lookup.
            db.rollback()
            existing_doc = db.scalar(find_existing)
            if existing_doc is None:
                raise
            document_id = _update_document_membership(existing_doc, db, user.id)
            return _reader_start(db, user, document_id)

        # -------------------------
        # Create synthetic DocumentSection (all text)
        # -------------------------
        section = DocumentSection(
            document_id=doc.id,
            section_key="txt:root",
            title=title,
            depth=0,
            parent_section_id=None,
            order_index=0,
            first_page_number=1,
            last_page_number=max(1, len(pages)),
        )
        db.add(section)
        db.flush()

        # -------------------------
        # Insert DocumentPages
        # -------------------------
        page_rows: list[DocumentPage] = []
        for i, page_text in enumerate(pages):
            page_row = DocumentPage(
                document_id=doc.id,
                page_number=i + 1,
                src_text=page_text,
                section_id=section.id,
                section_page_index=i,
            )
            page_rows.append(page_row)
    
        db.add_all(page_rows)
        db.flush()

        # -------------------------
        # Insert DocumentPageBlocks (one per page)
        # -------------------------
        block_rows: list[DocumentPageBlock] = []
        for page_row in page_rows:
            block_rows.append(
                DocumentPageBlock(
                    document_page_id=page_row.id,
                    block_index=0,
                    block_type="text",
                    tag="p",
                    text=page_row.src_text,
                    document_image_id=None,
                    alt=None,
                    char_start=None,
                    char_end=None,
                )
            )

        db.add_all(block_rows)

        # -------------------------
        # Create membership in UserDocuments / flush DB
        # -------------------------
        document_id = doc.id
        db.add(UserDocuments(user_id=user.id, document_id=document_id))
        db.flush()
        db.commit()

        return _reader_start(db, user, document_id)
    
    except SQLAlchemyError as e:
        db.rollback()
        logger.exception(
            "Failed to save text document title=%r src_lang=%s user_id=%s",
            title,
            src_lang,
            user.id,
        )
        raise HTTPException(status_code=500, detail=f"Failed to save document: {str(e)}")


def _epub_image_row(document_id: int, img: EpubImage) -> DocumentImage:
    return DocumentImage(
        document_id=document_id,
        image_key=img.image_key,
        href=img.href,
        media_type=img.media_type,
        byte_length=img.byte_length,
        content_sha256=hashlib.sha256(img.data).hexdigest(),
        data=img.data,
    )


def _restore_epub_display(db: Session, doc: Document, pages: list[EpubPage]) -> None:
    """Attach display hints only after checking every existing text block and page."""
    db.execute(select(Document.id).where(Document.id == doc.id).with_for_update()).one()
    saved = db.scalars(select(DocumentPage).where(DocumentPage.document_id == doc.id)
                       .order_by(DocumentPage.page_number)).all()
    rows = db.scalars(select(DocumentPageBlock).join(DocumentPage)
                      .where(DocumentPage.document_id == doc.id, DocumentPageBlock.block_type == "text")).all()
    positions = {(row.document_page_id, row.block_index): row for row in rows}
    updates = []
    mismatch = HTTPException(409, "This EPUB now parses into different text or pages. The existing reading was preserved.")
    if len(saved) != len(pages):
        raise mismatch
    for number, (page, parsed) in enumerate(zip(saved, pages), start=1):
        if page.page_number != number or page.src_text != parsed.get_page_text():
            raise mismatch
        for index, block in enumerate(parsed.blocks):
            if block.type == "text":
                row = positions.pop((page.id, index), None)
                if row is None or row.text != block.text:
                    raise mismatch
                updates.append((row, block.display))
    if positions:
        raise mismatch
    for row, display in updates:
        row.display = display
    doc.epub_display_version = EPUB_DISPLAY_VERSION


def _restore_epub_image_blocks(
    db: Session, document_id: int, epub_doc: EpubDocument, pages: list[EpubPage]
) -> bool:
    """Fill gaps left by unresolved image references on a byte-identical re-upload."""

    # Serialize repairs before checking which positions are still missing.
    db.execute(select(Document.id).where(Document.id == document_id).with_for_update()).one()
    saved_pages = db.execute(
        select(DocumentPage.id, DocumentPage.page_number, DocumentPage.src_text)
        .where(DocumentPage.document_id == document_id)
        .order_by(DocumentPage.page_number)
    ).all()
    if len(saved_pages) != len(pages):
        return False

    saved_blocks = db.execute(
        select(DocumentPageBlock.document_page_id, DocumentPageBlock.block_index, DocumentPageBlock.text)
        .join(DocumentPage, DocumentPage.id == DocumentPageBlock.document_page_id)
        .where(DocumentPage.document_id == document_id)
    )
    positions = {(page_id, index): text for page_id, index, text in saved_blocks}
    missing = []
    complete = True
    for number, (saved, parsed) in enumerate(zip(saved_pages, pages), start=1):
        # Only backfill the original layout. Translations and progress use these page IDs.
        if saved.page_number != number or saved.src_text != parsed.get_page_text():
            return False
        for index, block in enumerate(parsed.blocks):
            position = (saved.id, index)
            if block.type == "text":
                if positions.get(position) != block.text:
                    return False
            elif position not in positions:
                image = epub_doc.images.get(block.image_key)
                if image and image.data:
                    missing.append((saved.id, index, block))
                else:
                    complete = False
            elif positions[position] is not None:
                return False
    if not missing:
        return complete

    image_ids = dict(db.execute(
        select(DocumentImage.image_key, DocumentImage.id)
        .where(DocumentImage.document_id == document_id)
    ).all())
    missing_keys = {block.image_key for _, _, block in missing} - image_ids.keys()
    rows = [
        _epub_image_row(document_id, epub_doc.images[key])
        for key in missing_keys
    ]
    db.add_all(rows)
    db.flush()
    image_ids.update((row.image_key, row.id) for row in rows)
    db.add_all([
        DocumentPageBlock(
            document_page_id=page_id,
            block_index=index,
            block_type="image",
            document_image_id=image_ids[block.image_key],
            alt=block.alt,
        )
        for page_id, index, block in missing
    ])
    return complete


def _repair_epub_section_titles(db: Session, document_id: int, contents: bytes) -> None:
    """Replace legacy filename labels only when the original TOC identifies the same section."""
    # The old importer kept the child -> parent relationship even when it used
    # the spine filename for the parent. Ordinary unlisted spine pages need no repair.
    parent_ids = select(DocumentSection.parent_section_id).where(
        DocumentSection.document_id == document_id, DocumentSection.parent_section_id.is_not(None)
    )
    sections = db.scalars(select(DocumentSection).where(DocumentSection.id.in_(parent_ids)))
    fallback_sections = [
        section for section in sections
        if section.section_key.endswith("#")
        and section.title == Path(section.section_key[:-1]).stem.replace("_", " ").replace("-", " ").strip()
    ]
    if fallback_sections:
        titles = EpubParser().toc_titles(contents)
        for section in fallback_sections:
            if title := titles.get(section.section_key):
                section.title = title


def _save_epub_cover(
    db: Session, doc: Document, data: bytes | None, media_type: str | None,
) -> None:
    if doc.cover_image_id is not None or not data or not media_type:
        return

    digest = hashlib.sha256(data).hexdigest()
    image_id = db.scalar(
        select(DocumentImage.id)
        .where(DocumentImage.document_id == doc.id, DocumentImage.content_sha256 == digest)
        .order_by(DocumentImage.id)
        .limit(1)
    )
    if image_id is None:
        key = f"__cover__:{digest[:16]}"
        db.execute(
            insert(DocumentImage)
            .values(
                document_id=doc.id, image_key=key, href="__cover__",
                media_type=media_type, byte_length=len(data), content_sha256=digest, data=data,
            )
            .on_conflict_do_nothing(index_elements=[DocumentImage.document_id, DocumentImage.image_key])
        )
        image_id = db.scalar(select(DocumentImage.id).where(
            DocumentImage.document_id == doc.id, DocumentImage.image_key == key,
        ))
    doc.cover_image_id = image_id


def _save_epub_document(
    *,
    epub_doc: EpubDocument,
    file_bytes: bytes,
    source_file_hash: str | None = None,
    source_filename: str | None,
    title: str,
    src_lang: str,
    db: Session,
    user: AppUser,
) -> DocumentSaveResponse:
    """
    Given a parsed .epub's EpubDocument information, splits into pages
    and saves the Document / DocumentPages to database
    """
    # -------------------------
    # Build EpubPages / Per-page texts + Full text
    # -------------------------
    epub_pages = epub_doc.build_pages(max_chars=1800)

    page_texts = [p.get_page_text() for p in epub_pages]
    full_src_text = "\n\n".join(t for t in page_texts if t).strip()

    # -------------------------
    # Compute text / file hashes
    # -------------------------
    src_text_hash = _text_sha256(_normalize_text_for_hash(full_src_text))

    # -------------------------
    # Dedupe by source_file_hash
    # -------------------------
    if source_file_hash is None:
        source_file_hash = hashlib.sha256(file_bytes).hexdigest()
    existing_doc = _get_existing_uploaded_document(
        db=db,
        user_id=user.id,
        source_kind="epub",
        source_file_hash=source_file_hash,
        src_lang=src_lang,
        src_text_hash=src_text_hash,
    )

    try:
        # -------------------------
        # If doc exists, ensure user membership / return ID
        # -------------------------
        if existing_doc is not None:
            if existing_doc.source_file_hash in (source_file_hash, _personal_hash(user.id, source_file_hash)):
                _repair_epub_section_titles(db, existing_doc.id, file_bytes)
                if existing_doc.epub_display_version != EPUB_DISPLAY_VERSION and not db.scalar(
                    select(CatalogEdition.document_id).where(CatalogEdition.document_id == existing_doc.id).limit(1)
                ):
                    _restore_epub_display(db, existing_doc, epub_pages)
                if not existing_doc.epub_images_complete:
                    existing_doc.epub_images_complete = _restore_epub_image_blocks(
                        db, existing_doc.id, epub_doc, epub_pages
                    )
                _save_epub_cover(db, existing_doc, epub_doc.cover_bytes, epub_doc.cover_media_type)
            document_id = _update_document_membership(existing_doc, db, user.id)
            return _reader_start(db, user, document_id)
        
        # -------------------------
        # Otherwise, create Document
        # -------------------------
        doc = Document(
            title=title,
            source_kind="epub",
            source_filename=source_filename,
            source_file_hash=_personal_hash(user.id, source_file_hash),
            src_text=full_src_text,
            src_text_hash=_personal_hash(user.id, src_text_hash),
            src_lang=src_lang,
            total_pages=len(epub_pages),
            source_file_title=epub_doc.title,
            source_file_author=epub_doc.author,
            source_file_language=epub_doc.language,
        )
        db.add(doc)
        db.flush()

        # -------------------------
        # Insert DocumentImages
        # -------------------------
        image_rows = [
            _epub_image_row(doc.id, img) for img in epub_doc.images.values() if img.data
        ]

        db.add_all(image_rows)
        db.flush()

        _save_epub_cover(db, doc, epub_doc.cover_bytes, epub_doc.cover_media_type)
        db.flush()

        # -- Construct mapping: DocumentImage.image_key -> DocumentImage.id
        image_key_to_image_id = {r.image_key: r.id for r in image_rows}

        # -------------------------
        # Insert DocumentSections
        # -------------------------
        section_rows: list[DocumentSection] = []
        ordered_sections = _derive_ordered_sections(epub_doc, epub_pages)

        for sec in ordered_sections:
            row = DocumentSection(
                document_id=doc.id,
                section_key=sec["section_key"],
                title=sec["title"],
                depth=sec["depth"],
                parent_section_id=None,
                order_index=sec["order_index"],
                first_page_number=sec["first_page_number"],
                last_page_number=sec["last_page_number"],
            )
            section_rows.append(row)

        db.add_all(section_rows)
        db.flush()

        # -------------------------
        # Update DocumentSections parent_section_ids
        # -------------------------
        sec_row_by_key = {row.section_key: row for row in section_rows}
        sec_meta_by_key = {s["section_key"]: s for s in ordered_sections}

        for row in section_rows:
            pk = sec_meta_by_key[row.section_key].get("parent_key")
            if pk and pk in sec_row_by_key:
                row.parent_section_id = sec_row_by_key[pk].id
        db.flush()

        # -------------------------
        # Insert DocumentPages (map to DocumentSections)
        # -------------------------
        sec_id_by_key = {r.section_key: r.id for r in section_rows}
        # -- Track section pages
        curr_sec_id = None
        sec_local_index = 0

        page_rows: list[DocumentPage] = []
        for i, page in enumerate(epub_pages):
            section_id = sec_id_by_key.get(page.section_key)

            # -- Reset section page index on new section
            if section_id != curr_sec_id:
                sec_local_index = 0
                curr_sec_id = section_id

            row = DocumentPage(
                document_id=doc.id,
                page_number=i + 1,    # 1-indexed
                src_text=page.get_page_text(),
                section_id=section_id,
                section_page_index=sec_local_index,
            )
            page_rows.append(row)
            sec_local_index += 1
        
        db.add_all(page_rows)
        db.flush()

        # -------------------------
        # Insert DocumentPageBlocks
        # -------------------------
        block_rows: list[DocumentPageBlock] = []

        doc.epub_display_version = EPUB_DISPLAY_VERSION
        doc.epub_images_complete = True
        for page_i, page in enumerate(epub_pages):
            page_row = page_rows[page_i]
            
            for block_i, block in enumerate(page.blocks):
                # -- Text block
                if block.type == "text":
                    block_rows.append(
                        DocumentPageBlock(
                            document_page_id=page_row.id,
                            block_index=block_i,
                            block_type="text",
                            display=block.display,
                            tag=block.tag,
                            text=block.text,
                            document_image_id=None,
                            alt=None,
                            char_start=None,
                            char_end=None,
                        )
                    )
                # -- Image block
                else:
                    img_fk = image_key_to_image_id.get(block.image_key)
                    if img_fk is None:
                        doc.epub_images_complete = False
                        continue
                    block_rows.append(
                        DocumentPageBlock(
                            document_page_id=page_row.id,
                            block_index=block_i,
                            block_type="image",
                            tag=None,
                            text=None,
                            document_image_id=img_fk,
                            alt=block.alt,
                            char_start=None,
                            char_end=None,
                        )
                    )

        db.add_all(block_rows)
        db.flush()

        # -------------------------
        # Create user_documents membership
        # -------------------------
        document_id = _update_document_membership(doc, db, user.id)
        return _reader_start(db, user, document_id)
    
    except HTTPException:
        db.rollback()
        raise

    except IntegrityError as e:
        db.rollback()

        # Only a racing first import can satisfy a failed insert. A failed
        # repair rolled back its image blocks and must surface the error.
        if existing_doc is None:
            concurrent_doc = _get_existing_uploaded_document(
                db=db,
                user_id=user.id,
                source_kind="epub",
                source_file_hash=source_file_hash,
                src_lang=src_lang,
                src_text_hash=src_text_hash,
            )
            if concurrent_doc is not None:
                document_id = _update_document_membership(concurrent_doc, db, user.id)
                return _reader_start(db, user, document_id)

        logger.exception(
            "Integrity error while saving EPUB document title=%r src_lang=%s source_filename=%r user_id=%s",
            title,
            src_lang,
            source_filename,
            user.id,
        )
        raise HTTPException(status_code=500, detail=f"Failed to save document: {str(e)}")

    except SQLAlchemyError as e:
        db.rollback()
        logger.exception(
            "Failed to save EPUB document title=%r src_lang=%s source_filename=%r user_id=%s",
            title,
            src_lang,
            source_filename,
            user.id,
        )
        raise HTTPException(status_code=500, detail=f"Failed to save document: {str(e)}")


def _save_pdf_document(
    *,
    pdf_doc: PdfDocument,
    file_bytes: bytes,
    source_file_hash: str | None = None,
    source_filename: str | None,
    title: str,
    src_lang: str,
    db: Session,
    user: AppUser,
) -> DocumentSaveResponse:
    """
    Given a parsed .pdf's PdfDocument information, splits into pages
    and saves the Document / DocumentPages to database
    """
    # -------------------------
    # Build PdfPages / Per-page texts + Full text
    # -------------------------
    pdf_pages = pdf_doc.pages

    full_src_text = strip_control_chars(pdf_doc.get_full_text()) or ""
    sanitized_title = strip_control_chars(title) or title
    sanitized_source_filename = strip_control_chars(source_filename)
    sanitized_source_file_title = strip_control_chars(pdf_doc.title)
    sanitized_source_file_author = strip_control_chars(pdf_doc.author)
    sanitized_source_file_language = strip_control_chars(pdf_doc.language)

    # -------------------------
    # Compute text / file hashes
    # -------------------------
    # Distinct editions can have identical prose and different printed layouts.
    source_file_hash = source_file_hash or _pdf_import_hash(file_bytes, src_lang=src_lang)
    src_text_hash = source_file_hash
    existing_doc = _get_existing_uploaded_document(
        db=db,
        user_id=user.id,
        source_kind="pdf",
        source_file_hash=source_file_hash,
        src_lang=src_lang,
        src_text_hash=src_text_hash,
    )

    try:
        # -------------------------
        # If doc exists, ensure user membership / return ID
        # -------------------------
        if existing_doc is not None:
            document_id = _update_document_membership(existing_doc, db, user.id)
            return _reader_start(db, user, document_id)
        
        # -------------------------
        # Otherwise, create Document
        # -------------------------
        doc = Document(
            title=sanitized_title,
            source_kind="pdf",
            source_filename=sanitized_source_filename,
            source_file_hash=_personal_hash(user.id, source_file_hash),
            src_text=full_src_text,
            src_text_hash=_personal_hash(user.id, src_text_hash),
            src_lang=src_lang,
            total_pages=len(pdf_pages),
            source_file_title=sanitized_source_file_title,
            source_file_author=sanitized_source_file_author,
            source_file_language=sanitized_source_file_language,
            cover_image_id=None,
        )
        db.add(doc)
        db.flush()

        # -------------------------
        # Insert DocumentImages
        # -------------------------
        image_rows: list[DocumentImage] = []
        for image_key, img in pdf_doc.images.items():
            if not img.data:
                continue
            row = DocumentImage(
                document_id=doc.id,
                image_key=image_key,
                href=img.href,
                media_type=img.media_type,
                byte_length=img.byte_length,
                content_sha256=hashlib.sha256(img.data).hexdigest(),
                data=img.data,
            )
            image_rows.append(row)

        db.add(DocumentImage(document_id=doc.id, image_key="pdf-source", href="pdf-source",
                             media_type="application/pdf", byte_length=len(file_bytes),
                             content_sha256=hashlib.sha256(file_bytes).hexdigest(), data=file_bytes))
        db.add_all(image_rows)
        db.flush()

        # -------------------------
        # Insert Cover Image (DocumentImage)
        # -------------------------
        cover_image_db_id: int | None = None

        if pdf_doc.cover_bytes:
            cover_sha = hashlib.sha256(pdf_doc.cover_bytes).hexdigest()

            cover_match = next(
                (r for r in image_rows if r.content_sha256 == cover_sha),
                None,
            )
            if cover_match is not None:
                cover_image_db_id = cover_match.id
            else:
                cover_key = f"__cover__:{cover_sha[:16]}"
                cover_row = DocumentImage(
                    document_id=doc.id,
                    image_key=cover_key,
                    href="__cover__",
                    media_type=pdf_doc.cover_media_type,
                    byte_length=len(pdf_doc.cover_bytes),
                    content_sha256=cover_sha,
                    data=pdf_doc.cover_bytes,
                )
                db.add(cover_row)
                db.flush()
                cover_image_db_id = cover_row.id

        doc.cover_image_id = cover_image_db_id
        db.flush()

        # -- Construct mapping: DocumentImage.image_key -> DocumentImage.id
        image_key_to_image_id = {r.image_key: r.id for r in image_rows}

        # -------------------------
        # Insert DocumentSections
        # -------------------------
        section_rows: list[DocumentSection] = []

        for sec in pdf_doc.sections:
            row = DocumentSection(
                document_id=doc.id,
                section_key=sec.key,
                title=strip_control_chars(sec.title) or "",
                depth=sec.depth,
                parent_section_id=None,
                order_index=sec.order_index,
                first_page_number=sec.first_page_number,
                last_page_number=sec.last_page_number,
            )
            section_rows.append(row)

        db.add_all(section_rows)
        db.flush()

        # -------------------------
        # Update DocumentSections parent_section_ids
        # -------------------------
        sec_row_by_key = {row.section_key: row for row in section_rows}
        sec_meta_by_key = {section.key: section for section in pdf_doc.sections}

        for row in section_rows:
            pk = sec_meta_by_key[row.section_key].parent_key
            if pk and pk in sec_row_by_key:
                row.parent_section_id = sec_row_by_key[pk].id
        db.flush()

        # -------------------------
        # Insert DocumentPages (map to DocumentSections)
        # -------------------------
        sec_id_by_key = {row.section_key: row.id for row in section_rows}

        page_rows: list[DocumentPage] = []

        for page in pdf_pages:
            page_row = DocumentPage(
                document_id=doc.id,
                page_number=page.page_number,
                src_text=strip_control_chars(page.get_page_text()) or "",
                section_id=sec_id_by_key.get(page.section_key),
                section_page_index=page.section_page_index,
            )
            page_rows.append(page_row)

        db.add_all(page_rows)
        db.flush()

        # -------------------------
        # Insert DocumentPageBlocks
        # -------------------------
        block_rows: list[DocumentPageBlock] = []

        for page_i, page in enumerate(pdf_pages):
            page_row = page_rows[page_i]

            for block in page.blocks:
                # -------------------------
                # Text block
                # -------------------------
                if block.type == "text":
                    text = (strip_control_chars(block.text) or "").strip()
                    if not text:
                        continue

                    block_rows.append(
                        DocumentPageBlock(
                            document_page_id=page_row.id,
                            block_index=block.block_index,
                            block_type="text",
                            tag=block.tag,
                            text=text,
                            document_image_id=None,
                            alt=None,
                            char_start=None,
                            char_end=None,
                        )
                    )
                    continue

                # -------------------------
                # Image block
                # -------------------------
                if block.type == "image":
                    if not block.image_key:
                        continue

                    img_fk = image_key_to_image_id.get(block.image_key)
                    if img_fk is None:
                        continue

                    block_rows.append(
                        DocumentPageBlock(
                            document_page_id=page_row.id,
                            block_index=block.block_index,
                            block_type="image",
                            tag=None,
                            text=None,
                            document_image_id=img_fk,
                            alt=strip_control_chars(block.alt),
                            char_start=None,
                            char_end=None,
                        )
                    )

        db.add_all(block_rows)
        db.flush()

        # -------------------------
        # Create user_documents membership
        # -------------------------
        document_id = _update_document_membership(doc, db, user.id)
        return _reader_start(db, user, document_id)

    except IntegrityError as e:
        db.rollback()

        existing_doc = _get_existing_uploaded_document(
            db=db,
            user_id=user.id,
            source_kind="pdf",
            source_file_hash=source_file_hash,
            src_lang=src_lang,
            src_text_hash=src_text_hash,
        )
        if existing_doc is not None:
            document_id = _update_document_membership(existing_doc, db, user.id)
            return _reader_start(db, user, document_id)

        logger.exception(
            "Integrity error while saving PDF document title=%r src_lang=%s source_filename=%r user_id=%s",
            title,
            src_lang,
            source_filename,
            user.id,
        )
        raise HTTPException(status_code=500, detail=f"Failed to save document: {str(e)}")

    except SQLAlchemyError as e:
        db.rollback()
        logger.exception(
            "Failed to save PDF document title=%r src_lang=%s source_filename=%r user_id=%s",
            title,
            src_lang,
            source_filename,
            user.id,
        )
        raise HTTPException(status_code=500, detail=f"Failed to save document: {str(e)}")


# -------------------------
# POST: /api/documents
# -- Split raw text into pages, save Document / DocumentPages to database
# -------------------------
@router.post("")
def split_and_save(
    req: DocumentTextSaveRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> DocumentSaveResponse:
    """Save pasted text as a paginated document in the current user's library."""
    return _save_text_document(
        title=req.title,
        src_lang=req.src_lang,
        text=req.text,
        db=db,
        user=user,
    )


# -------------------------
# POST: /api/documents/browse
# -- Parse file and create new document
# -------------------------
@router.post("/pdf-preview")
def preview_pdf_upload(file: UploadFile, user: AppUser = Depends(get_current_app_user)):
    """Inspect the selected file without creating a library document."""
    try:
        with pymupdf.open(stream=file.file.read(), filetype="pdf") as doc:
            if doc.needs_pass or not len(doc):
                raise ValueError("Unavailable pages")
            kind, language = doc.xref_get_key(doc.pdf_catalog(), "Lang")
            language = language if kind in ("name", "string") else None
            cover, media_type = PdfParser().render_cover_image(doc=doc)
            # Include interior prose when the opening page is a cover or title.
            sample = " ".join(doc[i].get_text("text")[:4000] for i in sorted({0, min(1,len(doc)-1), len(doc)//2}))
            return {
                "language": language.lstrip("/") if language else None,
                "sample": sample,
                "cover": f"data:{media_type};base64," + base64.b64encode(cover).decode() if cover else None,
            }
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(422, "Could not preview this PDF") from exc


@router.post("/browse")
def create_document_with_file(
    title: str = Form(...),
    src_lang: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> DocumentSaveResponse:
    filename = file.filename or "unknown"
    suffix = Path(filename).suffix.lower()

    if src_lang == "ar" and suffix != ".txt":
        raise HTTPException(422, "Arabic beta accepts plain text only")
    # -- Read file as bytes
    contents = file.file.read()

    try:
        # =========================
        # ( .txt ): Extract raw text, split, and save
        # =========================
        if suffix == ".txt":
            text = contents.decode("utf-8", errors="replace")

            return _save_text_document(
                text=text,
                title=title,
                src_lang=src_lang,
                db=db,
                user=user,
            )

        if suffix in {".epub", ".pdf"}:
            file_hash = _pdf_import_hash(contents, src_lang=src_lang) if suffix == ".pdf" else hashlib.sha256(contents).hexdigest()
            known_file = _library_imports(user.id).where(
                Document.source_kind == suffix[1:], Document.source_file_hash.in_([file_hash, _personal_hash(user.id, file_hash)])
            )
            if suffix == ".pdf":
                # Older layout-enabled uploads used a file-only hash. Reuse one
                # only when its recorded language matches this upload.
                known_file = _library_imports(user.id).where(
                    Document.source_kind == "pdf", Document.src_lang == src_lang,
                    Document.source_file_hash.in_([file_hash, _personal_hash(user.id, file_hash), _pdf_import_hash(contents)]),
                )
            if suffix == ".epub":
                known_file = known_file.where(Document.epub_images_complete.is_(True), or_(
                    Document.epub_display_version == EPUB_DISPLAY_VERSION,
                    select(CatalogEdition.document_id).where(CatalogEdition.document_id == Document.id).exists(),
                ))
            existing = db.scalar(known_file)
            if existing is not None:
                if suffix == ".epub":
                    _repair_epub_section_titles(db, existing.id, contents)
                    if existing.cover_image_id is None and not existing.editorial_cover_id:
                        cover = EpubParser().read_cover(contents)
                        if cover:
                            _save_epub_cover(db, existing, *cover)
                document_id = _update_document_membership(existing, db, user.id)
                return _reader_start(db, user, document_id)

        # =========================
        # ( .epub ): Parse with EpubParser and return EpubDocument information
        # =========================
        if suffix == ".epub":
            epub_doc = EpubParser().build_document(epub_bytes=contents)

            return _save_epub_document(
                epub_doc=epub_doc,
                file_bytes=contents,
                source_file_hash=file_hash,
                source_filename=filename,
                title=title,
                src_lang=src_lang,
                db=db,
                user=user,
            )

        # =========================
        # ( .pdf ): Parse with PdfParser and return PdfDocument information
        # =========================
        if suffix == ".pdf":
            pdf_doc = PdfParser().build_document(pdf_bytes=contents, reader_layout=True)
            return _save_pdf_document(
                pdf_doc=pdf_doc,
                file_bytes=contents,
                source_file_hash=file_hash,
                source_filename=filename,
                title=title,
                src_lang=src_lang,
                db=db,
                user=user,
            )

        # =========================
        # ( 400 Error ): Unsupported file type
        # =========================
        raise HTTPException(400, f"Unsupported file type: {suffix}")

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(
            "Failed to upload document filename=%r suffix=%s size_bytes=%s src_lang=%s user_id=%s",
            filename,
            suffix,
            len(contents),
            src_lang,
            user.id,
        )
        raise HTTPException(500, f"Failed to process uploaded file {filename}: {e}") from e
    

# -------------------------
# GET: /api/documents/[documentId]
# -- Load a document and its translations
# -------------------------
def _reader_start(db: Session, user: AppUser, document_id: int) -> DocumentSaveResponse:
    reader = load_document(document_id, db=db, user=user, page_number=1)
    return DocumentSaveResponse(document_id=document_id, reader=reader)


@router.get("/{document_id}")
def load_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
    page_number: int | None = None,
) -> DocumentLoadResponse:
    # -------------------------
    # Authorize via user_documents ownership
    # -------------------------
    ed = reader_catalog_editions()
    entry = db.execute(
        select(Document, UserDocuments, CatalogBook.book_id, CatalogBook.original_lang,
               CatalogEdition.display_title)
        .options(defer(Document.src_text))
        .join(UserDocuments, UserDocuments.document_id == Document.id)
        .outerjoin(ed, ed.c.document_id == Document.id)
        .outerjoin(CatalogBook, CatalogBook.book_id == ed.c.book_id)
        # Saved bookmarks can point at an earlier publication of this edition.
        .outerjoin(CatalogEdition, (CatalogEdition.book_id == ed.c.book_id)
                   & (CatalogEdition.lang == ed.c.lang))
        .where(Document.id == document_id, UserDocuments.user_id == user.id)
        .order_by(ed.c.book_id, ed.c.lang)
        .limit(1)
    ).one_or_none()
    if entry is None:
        raise HTTPException(status_code=404, detail="Document not found")
    doc, membership, book_id, original_lang, edition_title = entry
    title = membership.custom_title or edition_title or doc.title
    cached = saved_bucket_document(db, doc, page_number) if book_id else None
    if cached:
        # Only the public layout is shared. Never cache a member's settings.
        reader = DocumentLoadResponse.model_validate({
            **cached, "title": title,
            "author": doc.source_file_author, "cover_url": doc.cover_url,
            "cover_image_id": doc.cover_image_id, "study_original": membership.study_original,
            "study_directions": membership.study_directions, "original_lang": original_lang,
        })
    else:
        reader = reader_document(db, doc, page_number, book_id, original_lang, membership)
    if book_id:
        apply_catalog_title(reader, doc.title, title)
    return reader


def apply_catalog_title(reader, source_title, title):
    reader.title = title
    # Some EPUBs repeat the import title as the first navigation entry.
    if reader.sections:
        first = reader.sections[0]
        if first.first_page_number == 1 and first.title == source_title:
            first.title = title


def reader_document(db, doc, page_number, book_id, original_lang, membership=None):
    """Serialize a document after the caller has resolved membership or a published edition."""
    custom_title = membership.custom_title if membership else None

    # -------------------------
    # Get DocumentSections by order_index
    # -------------------------
    sections = db.execute(
        select(DocumentSection)
        .where(DocumentSection.document_id == doc.id)
        .order_by(DocumentSection.order_index.asc())
    ).scalars().all()

    # -------------------------
    # Get DocumentPages by page_number
    # -------------------------
    page_query = select(DocumentPage).where(DocumentPage.document_id == doc.id)
    if page_number is not None:
        number = max(1, min(page_number, doc.total_pages))
        page_query = page_query.where(DocumentPage.page_number == number)
    pages = db.scalars(page_query.order_by(DocumentPage.page_number)).all()

    # -------------------------
    # Get DocumentPageBlocks by page_number -> block_index
    # -------------------------
    page_ids = [p.id for p in pages]

    blocks = db.execute(
        select(DocumentPageBlock)
        .where(DocumentPageBlock.document_page_id.in_(page_ids))
        .order_by(
            DocumentPageBlock.document_page_id.asc(),
            DocumentPageBlock.block_index.asc(),
        )
    ).scalars().all()

    # -- Group blocks per page
    blocks_by_page: dict[int, list[DocumentPageBlock]] = defaultdict(list)
    for b in blocks:
        blocks_by_page[b.document_page_id].append(b)

    # -------------------------
    # Get DocumentImages by ID
    # -------------------------
    image_query = select(
        DocumentImage.id, DocumentImage.media_type, DocumentImage.byte_length
    ).where(DocumentImage.document_id == doc.id)
    if page_number is not None:
        image_ids = {b.document_image_id for b in blocks if b.document_image_id is not None}
        image_query = image_query.where(DocumentImage.id.in_(image_ids))
    images = db.execute(image_query.order_by(DocumentImage.id)).all()

    # -------------------------
    # Determine most recent target language
    # -- Most recent PageTranslation whose document_page_id -> document_id / src_lang
    # -------------------------
    latest_tgt_lang = None
    if page_number is None:
        latest_tgt_lang = db.execute(
            select(PageTranslation.tgt_lang)
            .join(DocumentPage, DocumentPage.id == PageTranslation.document_page_id)
            .where(
                DocumentPage.document_id == doc.id,
                PageTranslation.src_lang == doc.src_lang,
                PageTranslation.tgt_lang != doc.src_lang,
            )
            .group_by(PageTranslation.tgt_lang)
            .order_by(
                func.count(PageTranslation.id).desc(),
                func.max(PageTranslation.created_at).desc(),
            )
            .limit(1)
        ).scalar_one_or_none()

    layout_ids = {}
    if doc.source_kind == "pdf":
        keys = [f"pdf-layout:{page.page_number}" for page in pages]
        layout_ids = dict(db.execute(select(DocumentImage.image_key, DocumentImage.id).where(
            DocumentImage.document_id == doc.id, DocumentImage.image_key.in_(keys)
        )).all())

    navigation, owners = reader_sections(db, doc, sections)
    return DocumentLoadResponse(
        study_original=membership.study_original if membership else True,
        study_directions=membership.study_directions if membership else {},
        document_id=doc.id,
        title=custom_title or doc.title,
        author=doc.source_file_author,
        source_kind=doc.source_kind,
        catalog_book_id=book_id,
        original_lang=original_lang,
        cover_image_id=doc.cover_image_id,
        cover_url=doc.cover_url,
        src_lang=doc.src_lang,
        tgt_lang=latest_tgt_lang,
        total_pages=doc.total_pages,
        pages=[
            DocumentPageOut(
                id=p.id,
                page_number=p.page_number,
                src_text=p.src_text,
                pdf_layout_id=layout_ids.get(f"pdf-layout:{p.page_number}"),
                section_id=owners[p.section_id].id if p.section_id in owners else p.section_id,
                section_page_index=(p.page_number - owners[p.section_id].first_page_number
                                    if p.section_id in owners and owners[p.section_id].id != p.section_id
                                    else p.section_page_index),
                blocks=[
                    DocumentPageBlockOut(
                        id=b.id,
                        block_index=b.block_index,
                        block_type=b.block_type,
                        display=b.display,
                        tag=b.tag,
                        text=b.text,
                        document_image_id=b.document_image_id,
                        alt=b.alt,
                    )
                    for b in blocks_by_page[p.id]
                ]
            )
            for p in pages
        ],
        sections=navigation,
        images=[
            DocumentImageOut(
                id=img.id,
                media_type=img.media_type,
                byte_length=img.byte_length,
            )
            for img in images
        ]
    )


# -------------------------
# Save the user's study direction for this document / null follows the default
# -------------------------
@router.patch("/{document_id}/study_direction", status_code=204)
def save_study_direction(
    document_id: int,
    direction: DocumentStudyDirection,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> Response:
    membership = db.scalar(select(UserDocuments).where(
        UserDocuments.document_id == document_id, UserDocuments.user_id == user.id,
    ).with_for_update())
    if membership is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if direction.tgt_lang:
        directions = dict(membership.study_directions or {})
        if direction.study_original is None:
            directions.pop(direction.tgt_lang, None)
        else:
            directions[direction.tgt_lang] = direction.study_original
        membership.study_directions = directions
    else:
        membership.study_original = direction.study_original
    db.commit()
    return Response(status_code=204)


# -------------------------
# GET: /api/documents/[documentId]/images/[documentImageId]
# -- Load image data for documentId / documentImageId
# -------------------------
@router.get("/{document_id}/images/{document_image_id}")
def load_image(
    document_id: int,
    document_image_id: int,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> Response:
    row = db.execute(
        select(DocumentImage)
        .join(Document, Document.id == DocumentImage.document_id)
        .join(UserDocuments, UserDocuments.document_id == Document.id)
        .where(
            DocumentImage.document_id == document_id,
            DocumentImage.id == document_image_id,
            UserDocuments.user_id == user.id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "Image not found")
    
    if row.media_type == "application/vnd.babeling.pdf-geometry+json" and row.image_key.startswith("pdf-layout:"):
        source = db.scalar(select(DocumentImage.data).join(Document, Document.id == DocumentImage.document_id).where(
            DocumentImage.document_id == document_id, Document.source_kind == "pdf",
            DocumentImage.image_key == "pdf-source",
        ))
        if source is None:
            raise HTTPException(404, "Original PDF unavailable")
        with pymupdf.open(stream=source, filetype="pdf") as pdf:
            layout = render_geometry(pdf, json.loads(row.data))
        return Response(content=json.dumps(layout, separators=(",", ":")), media_type="application/json",
                        headers={"Cache-Control": "private, max-age=3600"})
    return Response(
        content=catalog_image(db, row),
        media_type=row.media_type or "application/octet-stream",
        headers={
            "Content-Length": str(row.byte_length),
            "ETag": row.content_sha256,
            "Cache-Control": "private, max-age=3600",
        },
    )
