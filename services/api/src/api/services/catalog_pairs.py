"""Published translation-to-translation views without duplicate SQL payloads."""
import os

from fastapi import HTTPException
from sqlalchemy import text

from api.services.catalog_storage import _read


def translated_page(identity, original, reading, reference):
    """Call only after resolving an authorized direction on the active edition."""
    if original in (reading, reference):
        return None

    def lookup(release):
        page = release.page(identity.page_number, reading, reference)
        doc = page["document"]
        if (doc["document_id"] != identity.document_id or doc["original_lang"] != original
                or doc["pages"][0]["id"] != identity.page_id
                or bool(page["alignment"]) != bool(page["reference"])):
            raise ValueError("Stale translation pair")
        return page

    result = _read(identity, lookup)
    if result is None:
        # Returning an absent translation would trigger a new paid translation.
        raise HTTPException(503, "Published language pair temporarily unavailable")
    return result


def saved_pair(db, page_id, reading, reference):
    """The caller must first check access to the page and personal overrides."""
    if not os.getenv("CATALOG_BUCKET_RELEASES"):
        return None
    row = db.execute(text("""
        SELECT e.book_id, b.catalog_release, b.build_signature, b.original_lang,
               p.document_id, p.id AS page_id, p.page_number
          FROM document_pages p
          JOIN catalog_editions e ON e.document_id=p.document_id AND e.lang=:reading
          JOIN catalog_books b ON b.book_id=e.book_id
          JOIN catalog_language_pairs l ON l.book_id=e.book_id AND l.reading_lang=e.lang
                                       AND l.reference_lang=:reference
         WHERE p.id=:page_id AND b.original_lang NOT IN (:reading, :reference)
    """), dict(page_id=page_id, reading=reading, reference=reference)).one_or_none()
    return translated_page(row, row.original_lang, reading, reference) if row else None
