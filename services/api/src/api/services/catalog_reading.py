"""A publication-specific reading view. Physical pages and word IDs never change."""
from fastapi import HTTPException
from sqlalchemy import text


def reading_view(db, book_id, document_id):
    if not book_id or db.get_bind().dialect.name != "postgresql":
        return None
    row = db.execute(text("""
        SELECT p.hold_reason, v.layout
        FROM catalog_publication p
        JOIN catalog_books b USING (book_id)
        LEFT JOIN catalog_editions e ON e.book_id=b.book_id AND e.document_id=:doc
        LEFT JOIN catalog_reading_view v ON v.document_id=e.document_id
            AND v.build_signature=b.build_signature
        WHERE p.book_id=:book
    """), {"book":book_id,"doc":document_id}).first()
    if row and row.hold_reason:
        raise HTTPException(404, "Edition unavailable")
    return row.layout if row else None


def edition_notes(db, book_id):
    row = db.execute(text("""
        SELECT p.source_family, p.source_urls, p.edition_notes, b.original_lang
        FROM catalog_publication p JOIN catalog_books b USING (book_id)
        WHERE p.book_id=:book AND p.hold_reason IS NULL AND EXISTS (
            SELECT FROM catalog_editions e JOIN catalog_reading_view v USING(document_id)
            WHERE e.book_id=b.book_id AND v.build_signature=b.build_signature)
    """), {"book":book_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Edition unavailable")
    return dict(row)


def catalog_skips(db):
    """Return only navigation data, never the larger notes or source text."""
    if db.get_bind().dialect.name != "postgresql":
        return {}, set()
    rows = db.execute(text("""
        SELECT e.book_id, e.lang, e.document_id, v.layout->'skip' AS skip, p.hold_reason
        FROM catalog_editions e JOIN catalog_books b USING(book_id)
        JOIN catalog_publication p USING(book_id)
        LEFT JOIN catalog_reading_view v ON v.document_id=e.document_id
            AND v.build_signature=b.build_signature
    """)).all()
    return ({(r.book_id, r.lang, r.document_id): r.skip or [] for r in rows},
            {r.book_id for r in rows if r.hold_reason})


def document_skips(db, document_id):
    if db.get_bind().dialect.name != "postgresql":
        return []
    return db.scalar(text("""
        SELECT v.layout->'skip' FROM catalog_reading_view v
        JOIN catalog_editions e USING(document_id) JOIN catalog_books b USING(book_id)
        WHERE v.document_id=:doc AND v.build_signature=b.build_signature
    """), {"doc": document_id}) or []


def folio(page, total, skipped):
    # An old bookmark inside omitted matter resolves forward, or to the last page.
    return min(total - len(skipped), page - sum(n < page for n in skipped))
