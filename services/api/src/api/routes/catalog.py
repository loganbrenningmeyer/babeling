"""Browse published editions and open one through the normal library membership."""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, case, select, func, null
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from api.schemas.align import AlignResponse
from api.routes.documents import apply_catalog_title, reader_document
from sqlalchemy.orm import defer
from api.services.catalog_spelling import reading_alignment
from api.services.catalog_payloads import database_alignment, catalog_image
from api.services.catalog_pairs import require_release, translated_page
from api.services.catalog_reading import reading_view, edition_notes, catalog_skips
from api.services.catalog_storage import bucket_cover, published_bucket_page
from api.auth.users import get_current_app_user
from api.database.db import get_db
from api.database.models.catalog import has_catalog_form, reader_catalog_editions
from api.database.models import (
    AppUser, CatalogBook, CatalogEdition, CatalogLanguagePair, Document, DocumentImage,
    DocumentReadProgress, EditorialCover, UserDocuments, DocumentPage, DocumentPageBlock, PageTranslation,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("")
def catalog(db: Session = Depends(get_db)):
    form_column = CatalogBook.form if has_catalog_form(db) else null()
    editions = db.execute(
        select(CatalogBook.book_id, CatalogBook.author, CatalogBook.original_lang, CatalogBook.genres,
               CatalogBook.cover_path, CatalogEdition.lang, CatalogEdition.display_title,
               CatalogLanguagePair.reference_lang, Document.cover_image_id, Document.editorial_cover_id,
               Document.total_pages, form_column)
        .select_from(CatalogBook)
        .join(CatalogEdition, CatalogEdition.book_id == CatalogBook.book_id)
        .join(Document, Document.id == CatalogEdition.document_id)
        .join(CatalogLanguagePair, (CatalogLanguagePair.book_id == CatalogEdition.book_id)
              & (CatalogLanguagePair.reading_lang == CatalogEdition.lang))
        # The primary edition and pair mappings define the active library.
        .order_by(CatalogBook.catalog_release.is_not(None), CatalogBook.book_id,
                  CatalogEdition.lang, CatalogLanguagePair.reference_lang)
    ).all()
    layouts, held = catalog_skips(db)
    omitted = {(book, lang): len(skip) for (book, lang, _), skip in layouts.items()}
    cards = {}
    for book_id, author, original, genres, cover, lang, title, reference, image_id, editorial_id, pages, form in editions:
        if book_id in held:
            continue
        pages -= omitted.get((book_id, lang), 0)
        card = cards.setdefault(book_id, dict(
            id=book_id, author=author, original=original, genres=genres, form=form, cover=cover, editions={},
        ))
        if lang == original:
            if editorial_id:
                card["cover"] = EditorialCover.url(editorial_id)
            elif image_id is not None:
                card["cover"] = f"/api/catalog/{book_id}/cover"
        available = card["editions"].setdefault(lang, dict(title=title, totalPages=pages, references=[]))
        available["references"].append(reference)
    return list(cards.values())


@router.get("/library")
def catalog_library(db: Session = Depends(get_db), user: AppUser = Depends(get_current_app_user)):
    # Include memberships without progress and ignore references no longer offered for this edition.
    ed = reader_catalog_editions()
    matching_pair = select(CatalogLanguagePair.book_id).where(
        CatalogLanguagePair.book_id == ed.c.book_id,
        CatalogLanguagePair.reading_lang == ed.c.lang,
        CatalogLanguagePair.reference_lang == DocumentReadProgress.tgt_lang,
    ).correlate(ed, DocumentReadProgress).exists()
    rows = db.execute(
        select(ed.c.book_id, ed.c.lang, DocumentReadProgress.tgt_lang,
               DocumentReadProgress.current_page_number)
        .select_from(ed)
        .join(UserDocuments, UserDocuments.document_id == ed.c.document_id)
        .outerjoin(DocumentReadProgress, (DocumentReadProgress.document_id == ed.c.document_id)
                   & (DocumentReadProgress.user_id == UserDocuments.user_id) & matching_pair)
        .where(UserDocuments.user_id == user.id)
        .order_by(DocumentReadProgress.last_read_at.desc().nulls_last(), DocumentReadProgress.id.desc())
    ).all()
    library = {}
    supported = set(db.execute(select(CatalogLanguagePair.book_id, CatalogLanguagePair.reading_lang,
                                      CatalogLanguagePair.reference_lang).where(
        CatalogLanguagePair.book_id.in_({row[0] for row in rows})
    )).all()) if rows else set()
    active = {book for book, _, _ in supported}
    for book_id, reading, reference, page in rows:
        if book_id not in active:
            continue
        editions = library.setdefault(book_id, {})
        editions.setdefault(reading, {"reference": reference, "page": page or 1})
        if (book_id, reference, reading) in supported:
            editions.setdefault(reference, {"reference": reading, "page": page or 1})
    return library


@router.get("/editorial-covers/{cover_id}")
def editorial_cover(cover_id: str, db: Session = Depends(get_db)):
    data = bucket_cover(db, cover_id=cover_id)
    if data is None:
        cover = db.get(EditorialCover, cover_id)
        if cover is None:
            raise HTTPException(404, "Editorial cover not found")
        data = cover.data
    return Response(data, media_type="image/webp", headers={
        "Cache-Control": "public, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/{book_id}/edition")
def about_edition(book_id: str, db: Session = Depends(get_db)):
    return edition_notes(db, book_id)


@router.get("/{book_id}/cover")
def catalog_cover(book_id: str, db: Session = Depends(get_db)):
    reading_view(db, book_id, None)
    data = bucket_cover(db, book_id=book_id)
    if data is not None:
        return _cover_response(data, "image/webp")
    image = db.execute(
        select(func.coalesce(EditorialCover.data, DocumentImage.data),
               case((EditorialCover.id.is_not(None), "image/webp"), else_=DocumentImage.media_type))
        .select_from(CatalogBook)
        .join(CatalogEdition, (CatalogEdition.book_id == CatalogBook.book_id)
              & (CatalogEdition.lang == CatalogBook.original_lang))
        .join(Document, Document.id == CatalogEdition.document_id)
        .outerjoin(EditorialCover, EditorialCover.id == Document.editorial_cover_id)
        .outerjoin(DocumentImage, (DocumentImage.id == Document.cover_image_id)
                   & (DocumentImage.document_id == Document.id))
        .where(CatalogBook.book_id == book_id)
    ).one_or_none()
    if image is None or image[0] is None:
        raise HTTPException(404, "Catalog cover not found")
    return _cover_response(*image)


def _cover_response(data, media_type):
    return Response(data, media_type=media_type, headers={
        "Cache-Control": "public, max-age=300",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/{book_id}/pages/{page}")
def published_page(book_id: str, page: int, reading: str, reference: str,
                   db: Session = Depends(get_db), response: Response = None):
    # Resolve the public identity through the current published pair. Never look
    # up guest content by an arbitrary document ID or through personal translations.
    result = db.execute(
        select(CatalogEdition.display_title, CatalogBook.author, CatalogBook.original_lang, Document, PageTranslation,
               CatalogBook.book_id, CatalogBook.catalog_release, CatalogBook.build_signature,
               Document.id.label("document_id"), DocumentPage.id.label("page_id"), DocumentPage.page_number)
        .options(defer(Document.src_text))
        .select_from(CatalogEdition)
        .join(CatalogBook, CatalogBook.book_id == CatalogEdition.book_id)
        .join(CatalogLanguagePair, (CatalogLanguagePair.book_id == CatalogEdition.book_id)
              & (CatalogLanguagePair.reading_lang == CatalogEdition.lang))
        .join(Document, Document.id == CatalogEdition.document_id)
        .join(DocumentPage, DocumentPage.document_id == Document.id)
        .outerjoin(PageTranslation, (PageTranslation.document_page_id == DocumentPage.id)
                   & (PageTranslation.src_lang == reading) & (PageTranslation.tgt_lang == reference))
        .where(CatalogEdition.book_id == book_id, CatalogEdition.lang == reading,
               CatalogLanguagePair.reference_lang == reference, DocumentPage.page_number == page)
        .order_by(PageTranslation.id.desc()).limit(1)
    ).one_or_none()
    if result is None:
        raise HTTPException(404, "Published page not found")
    title, author, original_lang, doc, translation = result[:5]
    cached = translated_page(result, original_lang, reading, reference) if translation is None else None
    if cached is None:
        cached = published_bucket_page(result, reading, reference, translation)
    if cached is None and translation is None and original_lang not in (reading, reference):
        require_release(db, result.page_id, reading, reference)
    if response is not None:
        response.headers["X-Catalog-Source"] = "bucket" if cached else "database"
    if cached and cached["document"]["catalog_book_id"] == book_id:
        document = dict(cached["document"], reading_view=reading_view(db, book_id, doc.id))
        cached = {**cached, "document": document}
        document.update(title=title, author=author)
        sections = document.get("sections")
        if sections and sections[0]["first_page_number"] == 1 and sections[0]["title"] == doc.title:
            document["sections"] = [dict(sections[0], title=title), *sections[1:]]
        cached["alignment"] = reading_alignment(db, result.page_id, reading, reference, cached["alignment"])
        return cached
    data = database_alignment(db, translation) if translation else None
    reader = reader_document(db, doc, page, book_id, original_lang)
    apply_catalog_title(reader, doc.title, title)
    reader.reading_view = reading_view(db, book_id, doc.id)
    reader.author = author
    reader.cover_url = f"/api/catalog/{book_id}/cover"
    return dict(document=reader, reference=translation.translated_text if translation else "",
                alignment=reading_alignment(db, result.page_id, reading, reference,
                    AlignResponse.model_validate(data).model_dump(by_alias=True) if data else None))



@router.get("/{book_id}/editions/{reading}/images/{image_id}")
def published_image(book_id: str, reading: str, image_id: int, db: Session = Depends(get_db)):
    reading_view(db, book_id, None)
    image = db.scalar(select(DocumentImage)
        .join(CatalogEdition, CatalogEdition.document_id == DocumentImage.document_id)
        .where(CatalogEdition.book_id == book_id, CatalogEdition.lang == reading,
               DocumentImage.id == image_id, DocumentImage.media_type.in_(
                   ("image/png", "image/jpeg", "image/webp", "image/gif", "image/avif")),
               select(DocumentPageBlock.id).join(DocumentPage)
               .where(DocumentPageBlock.document_image_id == DocumentImage.id,
                      DocumentPage.document_id == CatalogEdition.document_id).exists()))
    if image is None:
        raise HTTPException(404, "Published illustration not found")
    return Response(catalog_image(db, image), media_type=image.media_type,
                    headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"})


class OpenEdition(BaseModel):
    reading: str
    reference: str
    published_document_id: int | None = Field(default=None, gt=0)


@router.post("/{book_id}/open")
def open_edition(book_id: str, choice: OpenEdition, db: Session = Depends(get_db),
                 user: AppUser = Depends(get_current_app_user)):
    editions = dict(db.execute(select(CatalogEdition.lang, CatalogEdition.document_id)
        .join(CatalogLanguagePair, (CatalogLanguagePair.book_id == CatalogEdition.book_id)
              & (CatalogLanguagePair.reading_lang == CatalogEdition.lang))
        .where(CatalogEdition.book_id == book_id, or_(
            (CatalogEdition.lang == choice.reading) & (CatalogLanguagePair.reference_lang == choice.reference),
            (CatalogEdition.lang == choice.reference) & (CatalogLanguagePair.reference_lang == choice.reading),
        ))).all())
    if choice.published_document_id is not None and editions.get(choice.reading) != choice.published_document_id:
        raise HTTPException(409, "The published edition has changed. Reopen this page.")
    if choice.reading not in editions:
        raise HTTPException(404, "This language pair is unavailable")

    # Serialize first opens so simultaneous opposite choices adopt the same edition.
    db.scalar(select(AppUser.id).where(AppUser.id == user.id).with_for_update())
    partners = {choice.reading: choice.reference, choice.reference: choice.reading}
    ed = reader_catalog_editions()
    saved_query = (select(DocumentReadProgress, ed.c.lang)
        .join(ed, ed.c.document_id == DocumentReadProgress.document_id)
        .where(DocumentReadProgress.user_id == user.id, ed.c.book_id == book_id,
               or_(*[(ed.c.lang == lang) & (DocumentReadProgress.tgt_lang == partners[lang])
                     for lang in editions]))
    )
    if choice.published_document_id is not None:
        # A guest selection pins token indices to this exact edition and direction.
        saved_query = saved_query.where(DocumentReadProgress.document_id == choice.published_document_id,
                                        DocumentReadProgress.tgt_lang == choice.reference)
    saved_row = db.execute(saved_query.order_by(DocumentReadProgress.last_read_at.desc(),
                                                DocumentReadProgress.id.desc()).limit(1)).first()
    saved, document_lang = saved_row if saved_row else (None, choice.reading)
    doc_id = saved.document_id if saved else editions[choice.reading]
    target = saved.tgt_lang if saved else choice.reference
    db.execute(insert(UserDocuments).values(user_id=user.id, document_id=doc_id)
               .on_conflict_do_update(index_elements=["user_id", "document_id"],
                                      set_={"last_opened_at": func.now()}))
    membership = db.scalar(select(UserDocuments).where(
        UserDocuments.user_id == user.id, UserDocuments.document_id == doc_id))
    membership.study_directions = {**(membership.study_directions or {}), target: document_lang == choice.reading}
    if saved is None:
        db.execute(insert(DocumentReadProgress).values(user_id=user.id, document_id=doc_id, tgt_lang=target)
                   .on_conflict_do_nothing(index_elements=["user_id", "document_id", "tgt_lang"]))
    else:
        saved.last_read_at = func.now()
    page = saved.current_page_number if saved else 1
    db.commit()
    return {"documentId": doc_id, "page": page, "target": target}
