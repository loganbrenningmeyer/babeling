"""Generate private replacements for pages in a reader's library."""
import logging
from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from api.database.db import SessionLocal
from api.database.models import Document, DocumentPage, DocumentReadProgress
from api.database.models.document_read_progress import ReaderPage
from api.routes.arabic import check_arabic_pair
from api.schemas.align import AlignRequest
from api.schemas.translate import TranslateResponse
from api.services.aligner import align_reader
from api.services.translation_pipeline import run_translation_pipeline

logger = logging.getLogger(__name__)


def progress_for_page(db, user_id, page_id, src_lang, tgt_lang):
    return db.scalar(select(DocumentReadProgress)
        .join(Document, Document.id == DocumentReadProgress.document_id)
        .join(DocumentPage, DocumentPage.document_id == Document.id)
        .where(DocumentPage.id == page_id, Document.src_lang == src_lang,
               DocumentReadProgress.user_id == user_id, DocumentReadProgress.tgt_lang == tgt_lang))


def generate_page_steps(
    db: Session, progress_id: int, page_id: int, edition: str | None, force: bool,
) -> Iterator[TranslateResponse | ReaderPage]:
    # Serialize work on just this reader's page. A failed model call rolls back both fields.
    db.execute(insert(ReaderPage).values(progress_id=progress_id, page_id=page_id).on_conflict_do_nothing())
    entry = db.scalar(select(ReaderPage).where(
        ReaderPage.progress_id == progress_id, ReaderPage.page_id == page_id,
    ).with_for_update().execution_options(populate_existing=True))
    progress = db.get(DocumentReadProgress, progress_id, populate_existing=True)
    if progress.translation_edition != edition:
        return
    if not force and entry.translated_text is not None and entry.edition == edition:
        yield entry
        return
    page = db.get(DocumentPage, page_id)
    document = db.get(Document, progress.document_id)
    if page.document_id != document.id or not page.src_text.strip():
        return
    check_arabic_pair(document.src_lang, progress.tgt_lang, document.source_kind)
    translation = run_translation_pipeline(page.src_text, document.src_lang, progress.tgt_lang)
    yield translation
    alignment = align_reader(AlignRequest(
        src_lang=document.src_lang, tgt_lang=progress.tgt_lang,
        paragraphs=[p.model_dump() for p in translation.paragraphs],
    ))
    entry.edition = edition
    entry.translated_text = translation.target_text
    entry.alignment_data = alignment.model_dump(mode="json", by_alias=True)
    db.commit()
    yield entry


def generate_page(db: Session, progress_id: int, page_id: int, edition: str | None, force: bool):
    for step in generate_page_steps(db, progress_id, page_id, edition, force):
        if isinstance(step, ReaderPage):
            return step
    return None


def refresh_visited_pages(progress_id: int, edition: str, page_ids: list[int]):
    for page_id in page_ids:
        with SessionLocal() as db:
            progress = db.get(DocumentReadProgress, progress_id)
            if progress is None or progress.translation_edition != edition:
                return
            try:
                generate_page(db, progress_id, page_id, edition, force=False)
            except Exception:
                logger.exception("Personal translation failed for progress %s, page %s", progress_id, page_id)
                # The persisted edition lets the reader retry this page on its next visit.
