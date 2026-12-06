"""Backfill published catalog documents from the approved WebP cover selections."""
import hashlib
import json
from pathlib import Path

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert

from api.database.db import SessionLocal
from api.database.models import CatalogEdition, Document, EditorialCover

COVERS = Path(__file__).resolve().parents[1] / "apps/web/public/catalog-covers"


def assign_editorial_cover(db, book_id, document_ids):
    if book_id not in json.loads((COVERS / "manifest.json").read_text()):
        return
    data = (COVERS / f"{book_id}.webp").read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError(f"Invalid editorial WebP for {book_id}")
    cover_id = hashlib.sha256(data).hexdigest()
    db.execute(insert(EditorialCover).values(id=cover_id, data=data).on_conflict_do_nothing())
    db.execute(update(Document).where(Document.id.in_(document_ids),
                                      Document.editorial_cover_id.is_distinct_from(cover_id))
               .values(editorial_cover_id=cover_id))


def backfill():
    with SessionLocal.begin() as db:
        book_ids = db.scalars(select(CatalogEdition.book_id).distinct().order_by(CatalogEdition.book_id)).all()
        for book_id in book_ids:
            # Serialize with publication before reading the current edition pointers.
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id, 0))"), {"id": book_id})
            documents = select(CatalogEdition.document_id).where(CatalogEdition.book_id == book_id)
            assign_editorial_cover(db, book_id, documents)


if __name__ == "__main__":
    backfill()
