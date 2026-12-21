from collections import defaultdict
from uuid import uuid4

from api.routes.arabic import check_arabic_pair
from api.services.catalog_pairs import saved_pair
from api.services.catalog_reading import catalog_skips, document_skips, folio
from api.services.personal_translations import refresh_visited_pages
from api.database.models.document_read_progress import ReaderPage
from fastapi import BackgroundTasks, APIRouter, Depends, HTTPException, Response
from sqlalchemy import delete, select, func, and_, update
from sqlalchemy.orm import Session, defer

from api.database.models.catalog import reader_catalog_editions, reader_edition_title
from api.database.delete_document import delete_document_rows
from api.database.db import get_db
from api.auth.users import get_current_app_user
from api.database.models import (
    AppUser,
    CatalogBook,
    GlossaryItem,
    Document,
    DocumentPage,
    DocumentReadProgress,
    PageTranslation,
    UserDocuments,
)
from api.schemas.library import (
    RenameLibraryDocument,
    LibraryDocumentOut,
    LibraryDocumentResponse,
    LibraryTranslationOut,
    LibraryTranslationResponse,
)


router = APIRouter(prefix="/library", tags=["library"])

def _get_accessible_document(
    db: Session,
    user_id: int,
    document_id: int,
) -> Document | None:
    """
    Returns Document if owned by user_id in user_documents, otherwise None
    """
    return db.execute(
        select(Document)
        .join(UserDocuments, UserDocuments.document_id == Document.id)
        .where(
            Document.id == document_id,
            UserDocuments.user_id == user_id,
        )
    ).scalar_one_or_none()

# -------------------------
# GET: /api/library/documents
# -- Fetches all of user's documents information for the library
# -------------------------
@router.get("/documents")
def get_library_documents(
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
    preview: bool = False,
) -> LibraryDocumentResponse:
    """The shelf needs a short excerpt. Keep full text for older API clients."""
    documents: list[LibraryDocumentOut] = []

    # -------------------------
    # Load library membership + shared document
    # -------------------------
    ed = reader_catalog_editions()
    catalog_book_id = (
        select(ed.c.book_id)
        .where(ed.c.document_id == Document.id)
        .correlate(Document)
        .order_by(ed.c.book_id)
        .limit(1)
        .scalar_subquery()
    )
    source = func.substr(Document.src_text, 1, 160) if preview else Document.src_text
    rows = db.execute(
        select(Document, UserDocuments, CatalogBook, source, reader_edition_title(Document))
        .options(defer(Document.src_text))
        .join(UserDocuments, UserDocuments.document_id == Document.id)
        .outerjoin(CatalogBook, CatalogBook.book_id == catalog_book_id)
        .where(UserDocuments.user_id == user.id)
        .order_by(UserDocuments.last_opened_at.desc())
    ).all()

    # Fetch all positions together so Library can compare the two directions of a pair.
    progress_by_document = defaultdict(list)
    if rows:
        progress_rows = db.scalars(select(DocumentReadProgress).where(
            DocumentReadProgress.user_id == user.id,
            DocumentReadProgress.document_id.in_([doc.id for doc, _, _, _, _ in rows]),
        ).order_by(DocumentReadProgress.last_read_at.desc(), DocumentReadProgress.id.desc()))
        for progress_row in progress_rows:
            progress_by_document[progress_row.document_id].append(progress_row)

    layouts, held = catalog_skips(db) if rows else ({}, set())
    skips = {doc_id: skip for (_, _, doc_id), skip in layouts.items()}
    for doc, user_doc, book, source_text, edition_title in rows:
        if book and book.book_id in held:
            continue
        skipped = skips.get(doc.id, [])
        progress = progress_by_document[doc.id]
        directions = user_doc.study_directions or {}
        documents.append(
            LibraryDocumentOut(
                id=doc.id,
                title=user_doc.custom_title or edition_title,
                author=doc.source_file_author,
                src_text=source_text,
                src_lang=doc.src_lang,
                source_kind=doc.source_kind,
                total_pages=doc.total_pages - len(skipped),
                catalog_book_id=book.book_id if book else None,
                catalog_title=book.title if book else None,
                catalog_author=book.author if book else None,
                original_lang=book.original_lang if book else None,
                cover_image_id=doc.cover_image_id,
                cover_url=doc.cover_url,
                last_opened_at=(
                    user_doc.last_opened_at.isoformat()
                    if user_doc.last_opened_at
                    else None
                ),
                latest_tgt_lang=progress[0].tgt_lang if progress else None,
                bookmarks=[dict(tgt_lang=r.tgt_lang, page=r.current_page_number,
                                folio=folio(r.current_page_number, doc.total_pages, skipped),
                                last_read_at=r.last_read_at.isoformat(),
                                study_original=directions.get(r.tgt_lang, user_doc.study_original)) for r in progress],
            )
        )

    return LibraryDocumentResponse(documents=documents)


# -------------------------
# GET: /api/library/documents/[document_id]/translations
# -- Gets a documents translations and their information
# -------------------------
@router.get("/documents/{document_id}/translations")
def get_library_document_translations(
    document_id: int,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> LibraryTranslationResponse:
    # -------------------------
    # 1) Authorize access + load document metadata
    # -------------------------
    doc = _get_accessible_document(db, user.id, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # -------------------------
    # 2) Read progress rows for this user/document (per tgt_lang)
    # -- Defines which translation cards are visible in this user's library
    # -------------------------
    progress_rows = db.execute(
        select(DocumentReadProgress).where(
            DocumentReadProgress.user_id == user.id,
            DocumentReadProgress.document_id == doc.id,
        )
        .order_by(DocumentReadProgress.last_read_at.desc(), DocumentReadProgress.id.desc())
    ).scalars().all()

    # -- User has not opened/read any translations for this document yet
    if not progress_rows:
        return LibraryTranslationResponse(translations=[])

    skipped = document_skips(db, doc.id)
    # Preview the current page first. On an image-only or untranslated page, fall
    # back to another personal page, then the most recent shared translation.
    preview_text = func.coalesce(ReaderPage.translated_text, PageTranslation.translated_text)
    ranked = (
        select(
            DocumentReadProgress.tgt_lang,
            func.coalesce(PageTranslation.id, -ReaderPage.page_id).label("page_translation_id"),
            preview_text.label("tgt_text"),
            func.row_number().over(
                partition_by=DocumentReadProgress.id,
                order_by=(
                    (DocumentPage.page_number == DocumentReadProgress.current_page_number).desc(),
                    ReaderPage.translated_text.is_not(None).desc(),
                    PageTranslation.created_at.desc().nulls_last(),
                    DocumentPage.id.desc(), PageTranslation.id.desc(),
                ),
            ).label("rank"),
        )
        .select_from(DocumentReadProgress)
        .join(DocumentPage, DocumentPage.document_id == DocumentReadProgress.document_id)
        .outerjoin(ReaderPage, and_(
            ReaderPage.progress_id == DocumentReadProgress.id, ReaderPage.page_id == DocumentPage.id,
        ))
        .outerjoin(PageTranslation, and_(
            PageTranslation.document_page_id == DocumentPage.id, PageTranslation.src_lang == doc.src_lang,
            PageTranslation.tgt_lang == DocumentReadProgress.tgt_lang,
        ))
        .where(DocumentReadProgress.user_id == user.id, DocumentReadProgress.document_id == doc.id,
               preview_text.is_not(None))
        .subquery()
    )
    previews = {row.tgt_lang: row for row in db.execute(select(ranked).where(ranked.c.rank == 1))}

    translations: list[LibraryTranslationOut] = []

    for progress in progress_rows:
        tgt_lang = progress.tgt_lang

        preview_row = previews.get(tgt_lang)
        preview = preview_row.tgt_text if preview_row else None
        if preview_row is None:
            page_id = db.scalar(select(DocumentPage.id).where(
                DocumentPage.document_id == doc.id,
                DocumentPage.page_number == progress.current_page_number))
            if page_id is not None:
                try:
                    pair = saved_pair(db, page_id, doc.src_lang, tgt_lang)
                except HTTPException as exc:
                    if exc.status_code != 503:
                        raise
                    pair = None
                if pair:
                    preview = pair["reference"]

        translations.append(
            LibraryTranslationOut(
                page_translation_id=int(preview_row.page_translation_id) if preview_row else None,
                tgt_text=preview,
                tgt_lang=tgt_lang,
                last_opened_at=(
                    progress.last_read_at.isoformat() if progress.last_read_at else None
                ),
                completion_percent=(folio(progress.current_page_number, doc.total_pages, skipped) * 100
                                    // (doc.total_pages - len(skipped))) if skipped else int(progress.completion_percent),
                folio=folio(progress.current_page_number, doc.total_pages, skipped),
                current_page_number=int(progress.current_page_number),
                total_pages=doc.total_pages - len(skipped),
            )
        )
    
    return LibraryTranslationResponse(translations=translations)


@router.post("/documents/{document_id}/translations", status_code=202)
def retranslate_document(
    document_id: int, tgt_lang: str, background_tasks: BackgroundTasks,
    db: Session = Depends(get_db), user: AppUser = Depends(get_current_app_user),
):
    document = _get_accessible_document(db, user.id, document_id)
    if document is None:
        raise HTTPException(404, "Document not found")
    progress = db.scalar(select(DocumentReadProgress).where(
        DocumentReadProgress.user_id == user.id, DocumentReadProgress.document_id == document_id,
        DocumentReadProgress.tgt_lang == tgt_lang,
    ).with_for_update())
    if progress is None:
        raise HTTPException(404, "Translation not found")
    check_arabic_pair(document.src_lang, tgt_lang, document.source_kind)
    edition = str(uuid4())
    progress.translation_edition = edition
    page_ids = list(db.scalars(select(ReaderPage.page_id).where(ReaderPage.progress_id == progress.id)))
    progress_id = progress.id
    db.commit()
    background_tasks.add_task(refresh_visited_pages, progress_id, edition, page_ids)
    return {"pages": len(page_ids)}


@router.patch("/documents/{document_id}", status_code=204)
def rename_library_document(
    document_id: int,
    body: RenameLibraryDocument,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> Response:
    # The custom title belongs to this user's library entry.
    updated_id = db.scalar(
        update(UserDocuments)
        .where(UserDocuments.user_id == user.id, UserDocuments.document_id == document_id)
        .values(custom_title=body.title)
        .returning(UserDocuments.id)
    )
    if updated_id is None:
        raise HTTPException(status_code=404, detail="Document not found")
    db.commit()
    return Response(status_code=204)


@router.delete("/documents/{document_id}", status_code=204)
def delete_library_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> Response:
    # Serialize last-reader cleanup and matching imports on the document row.
    owned = db.scalar(select(Document.id)
        .join(UserDocuments, UserDocuments.document_id == Document.id)
        .where(Document.id == document_id, UserDocuments.user_id == user.id)
        .with_for_update(of=(Document, UserDocuments), key_share=True))
    if owned is None:
        return Response(status_code=204)

    editions = reader_catalog_editions()
    is_catalog = db.scalar(select(select(editions.c.document_id).where(
        editions.c.document_id == document_id).exists()))
    personal_data = (UserDocuments, DocumentReadProgress, GlossaryItem)
    for model in ((UserDocuments, DocumentReadProgress) if is_catalog else personal_data):
        db.execute(delete(model).where(model.user_id == user.id, model.document_id == document_id))

    # Older removals could leave another reader's vocabulary without membership.
    if not is_catalog:
        retained = any(db.scalar(select(select(model.document_id).where(
            model.document_id == document_id).exists())) for model in personal_data)
        if not retained:
            delete_document_rows(db, document_id)
    db.commit()
    return Response(status_code=204)


@router.delete("/documents/{document_id}/translations", status_code=204)
def delete_library_translation(
    document_id: int,
    tgt_lang: str,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> Response:
    # Clear this language's library progress / keep shared page translations available.
    db.execute(delete(DocumentReadProgress).where(
        DocumentReadProgress.user_id == user.id,
        DocumentReadProgress.document_id == document_id,
        DocumentReadProgress.tgt_lang == tgt_lang,
    ))
    db.commit()
    return Response(status_code=204)
