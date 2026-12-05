"""Browse published editions and open one through the normal library membership."""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from api.auth.users import get_current_app_user
from api.database.db import get_db
from api.database.models import (
    AppUser, CatalogBook, CatalogEdition, CatalogLanguagePair, Document, DocumentImage,
    DocumentReadProgress, UserDocuments,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("")
def catalog(db: Session = Depends(get_db)):
    editions = db.execute(
        select(CatalogBook, CatalogEdition, CatalogLanguagePair.reference_lang, Document.cover_image_id)
        .join(CatalogEdition, CatalogEdition.book_id == CatalogBook.book_id)
        .join(Document, Document.id == CatalogEdition.document_id)
        .join(CatalogLanguagePair, (CatalogLanguagePair.book_id == CatalogEdition.book_id)
              & (CatalogLanguagePair.reading_lang == CatalogEdition.lang))
        .order_by(CatalogBook.book_id, CatalogEdition.lang, CatalogLanguagePair.reference_lang)
    )
    cards = {}
    for book, edition, reference, cover_image_id in editions:
        card = cards.setdefault(book.book_id, dict(
            id=book.book_id, author=book.author, original=book.original_lang,
            genres=book.genres, cover=book.cover_path, editions={},
        ))
        if edition.lang == book.original_lang and cover_image_id is not None:
            card["cover"] = f"/api/catalog/{book.book_id}/cover"
        available = card["editions"].setdefault(edition.lang, dict(title=edition.display_title, references=[]))
        available["references"].append(reference)
    return list(cards.values())


@router.get("/{book_id}/cover")
def catalog_cover(book_id: str, db: Session = Depends(get_db)):
    image = db.scalar(
        select(DocumentImage).select_from(CatalogBook)
        .join(CatalogEdition, (CatalogEdition.book_id == CatalogBook.book_id)
              & (CatalogEdition.lang == CatalogBook.original_lang))
        .join(Document, Document.id == CatalogEdition.document_id)
        .join(DocumentImage, (DocumentImage.id == Document.cover_image_id)
              & (DocumentImage.document_id == Document.id))
        .where(CatalogBook.book_id == book_id)
    )
    if image is None:
        raise HTTPException(404, "Catalog cover not found")
    return Response(image.data, media_type=image.media_type, headers={
        "Cache-Control": "public, max-age=300",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "X-Content-Type-Options": "nosniff",
    })


class OpenEdition(BaseModel):
    reading: str
    reference: str


@router.post("/{book_id}/open")
def open_edition(book_id: str, choice: OpenEdition, db: Session = Depends(get_db),
                 user: AppUser = Depends(get_current_app_user)):
    doc_id = db.scalar(select(CatalogEdition.document_id).join(
        CatalogLanguagePair, (CatalogLanguagePair.book_id == CatalogEdition.book_id)
        & (CatalogLanguagePair.reading_lang == CatalogEdition.lang)
    ).where(CatalogEdition.book_id == book_id, CatalogEdition.lang == choice.reading,
            CatalogLanguagePair.reference_lang == choice.reference))
    if doc_id is None:
        raise HTTPException(404, "This language pair is unavailable")
    db.execute(insert(UserDocuments).values(user_id=user.id, document_id=doc_id, study_original=True)
               .on_conflict_do_update(index_elements=["user_id", "document_id"],
                                      set_={"last_opened_at": func.now()}))
    page = db.scalar(select(DocumentReadProgress.current_page_number).where(
        DocumentReadProgress.user_id == user.id, DocumentReadProgress.document_id == doc_id,
        DocumentReadProgress.tgt_lang == choice.reference))
    db.commit()
    return {"documentId": doc_id, "page": page or 1, "target": choice.reference}
