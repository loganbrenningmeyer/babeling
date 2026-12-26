"""Published translation-to-translation views without duplicate SQL payloads."""
import os

from fastapi import HTTPException
from sqlalchemy import text

from api.services.catalog_storage import LATER_LANGS, _read, released


def translated_page(identity, original, reading, reference):
    """Call only after resolving an authorized direction on the active edition."""
    if original in (reading, reference) or not released(identity, reading, reference):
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


def require_release(db, page_id, reading, reference):
    """A later pair without a SQL row must not look untranslated if its links are in a release.

    Call when no release answered. A page published that way marks its
    original-language rows; a blank page has none.
    """
    if not LATER_LANGS & {reading, reference}:
        return
    if db.execute(text("""SELECT 1 FROM page_translations
            WHERE document_page_id=:page AND src_lang=:reading
              AND alignment_data->>'storedIn'='release' LIMIT 1"""),
            dict(page=page_id, reading=reading)).first():
        raise HTTPException(503, "Published language pair temporarily unavailable")


def saved_pair(db, page_id, reading, reference):
    """The caller must first check access to the page and personal overrides."""
    if not os.getenv("CATALOG_BUCKET_RELEASES") and not LATER_LANGS & {reading, reference}:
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
    if not row:
        return None
    page = None
    if os.getenv("CATALOG_BUCKET_RELEASES"):
        page = translated_page(row, row.original_lang, reading, reference)
    if page is None:
        require_release(db, page_id, reading, reference)
    return page
