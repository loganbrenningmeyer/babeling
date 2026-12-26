"""Resolve shared payloads from pinned releases, the archive or legacy SQL."""
import os

from api.services.catalog_archive import archived_payload
from api.services.catalog_storage import bucket_page, bucket_image
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session


def catalog_alignment(db: Session, row):
    page = bucket_page(db, row)
    return page["alignment"] if page else database_alignment(db, row)


# A published row whose word links exist only in the pinned release object.
IN_RELEASE = {"storedIn": "release"}


def database_alignment(db: Session, row):
    if row.alignment_data == IN_RELEASE:
        raise HTTPException(503, "Published alignment unavailable")
    if row.catalog_payload_id is None or row.alignment_data:
        return row.alignment_data
    if os.getenv("CATALOG_ARCHIVE_SHA256"):
        return archived_payload(row)
    # The ID names the immutable release record. Check its languages and preview
    # before attaching word indices to the text displayed by the reader.
    data = db.execute(text("""
        SELECT alignment_data FROM catalog_payload.page_translations
         WHERE id=:id AND src_lang=:src AND tgt_lang=:tgt AND translated_text=:preview
    """), dict(id=row.catalog_payload_id, src=row.src_lang, tgt=row.tgt_lang,
               preview=row.translated_text)).scalar_one_or_none()
    if data is None:
        raise HTTPException(503, "Published alignment unavailable")
    return data


def catalog_image(db: Session, row):
    if row.catalog_payload_id is None:
        return row.data
    image = bucket_image(db, row)
    if image is not None:
        return image
    if os.getenv("CATALOG_ARCHIVE_SHA256"):
        return archived_payload(row, image=True)
    data = db.execute(text("""
        SELECT data FROM catalog_payload.document_images
         WHERE id=:id AND content_sha256=:digest AND byte_length=:length
    """), dict(id=row.catalog_payload_id, digest=row.content_sha256,
               length=row.byte_length)).scalar_one_or_none()
    if data is None:
        raise HTTPException(503, "Published image unavailable")
    return bytes(data)
