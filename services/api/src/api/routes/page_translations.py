from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.auth.users import get_current_app_user
from api.database.db import get_db
from api.database.models import (
    AppUser, 
    Document, 
    DocumentPage, 
    PageTranslation,
    UserDocuments,
)
from api.schemas.page_translations import (
    SavePageTranslationRequest,
    PageTranslationOut,
    PageTranslationResponse,
)
from api.database.models.document_read_progress import ReaderPage
from api.routes.read_progress import save_read_progress
from api.schemas.read_progress import SaveReadProgressRequest
from api.services.personal_translations import progress_for_page, generate_page
from api.services.aligner import saved_reader_alignment, upgrade_saved_alignment

router = APIRouter(prefix="/page_translations", tags=["page_translations"])


def _serialize_page_translation(row: PageTranslation) -> PageTranslationOut:
    return PageTranslationOut(
        id=row.id,
        document_page_id=row.document_page_id,
        src_lang=row.src_lang,
        tgt_lang=row.tgt_lang,
        translated_text=row.translated_text,
        alignment_data=saved_reader_alignment(row.alignment_data, row.src_lang, row.tgt_lang),
        created_at=row.created_at.isoformat() if row.created_at else None,
    )


def _assert_page_access(
    db: Session,
    user: AppUser,
    document_page_id: int,
) -> None:
    # -------------------------
    # Validate page access via user_documents ownership
    # -- DocumentPage -> Document -> UserDocuments
    # -------------------------
    page_id = db.execute(
        select(DocumentPage.id)
        .join(Document, Document.id == DocumentPage.document_id)
        .join(UserDocuments, UserDocuments.document_id == Document.id)
        .where(
            DocumentPage.id == document_page_id,
            UserDocuments.user_id == user.id,
        )
    ).scalar_one_or_none()

    if page_id is None:
        raise HTTPException(status_code=404, detail="Document page not found")


def _personal_response(entry, src_lang, tgt_lang):
    return PageTranslationOut(
        id=-entry.page_id, document_page_id=entry.page_id, src_lang=src_lang, tgt_lang=tgt_lang,
        translated_text=entry.translated_text, alignment_data=entry.alignment_data, created_at=None,
    )


@router.put("")
def refresh_page_translation(
    document_page_id: int, src_lang: str, tgt_lang: str, force: bool = False,
    db: Session = Depends(get_db), user: AppUser = Depends(get_current_app_user),
) -> PageTranslationResponse:
    _assert_page_access(db, user, document_page_id)
    progress = progress_for_page(db, user.id, document_page_id, src_lang, tgt_lang)
    if force and progress is None:
        # A cached page can be ready before the reader's debounced progress save.
        page = db.get(DocumentPage, document_page_id)
        if db.get(Document, page.document_id).src_lang != src_lang:
            raise HTTPException(400, "Source language does not match the document")
        save_read_progress(SaveReadProgressRequest(
            document_id=page.document_id, tgt_lang=tgt_lang, current_page_number=page.page_number,
        ), db, user)
        progress = progress_for_page(db, user.id, document_page_id, src_lang, tgt_lang)
    if progress is None or (not force and progress.translation_edition is None):
        raise HTTPException(409, "Reading progress changed. Open the page again.")
    entry = generate_page(db, progress.id, document_page_id, progress.translation_edition, force)
    if entry is None:
        raise HTTPException(409, "Page or translation edition changed")
    return PageTranslationResponse(page_translation=_personal_response(entry, src_lang, tgt_lang))


# -------------------------
# GET: /api/page_translations
# -- Load saved page translation
# -------------------------
@router.get("")
@router.patch("")
def load_page_translation(
    request: Request,
    document_page_id: int = Query(...),
    src_lang: str = Query(...),
    tgt_lang: str = Query(...),
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> PageTranslationResponse:
    _assert_page_access(db, user, document_page_id)

    progress = progress_for_page(db, user.id, document_page_id, src_lang, tgt_lang)
    entry = db.get(ReaderPage, (progress.id, document_page_id)) if progress else None
    refresh_personal = bool(progress and progress.translation_edition and
                            (entry is None or entry.edition != progress.translation_edition))
    if entry is not None and entry.translated_text is not None:
        return PageTranslationResponse(page_translation=_personal_response(entry, src_lang, tgt_lang),
                                       refresh_personal=refresh_personal)

    # -------------------------
    # Fetch page translation from database
    # -------------------------
    row = db.execute(
        select(PageTranslation)
        .where(
            PageTranslation.document_page_id == document_page_id,
            PageTranslation.src_lang == src_lang,
            PageTranslation.tgt_lang == tgt_lang,
        )
        .order_by(PageTranslation.id.desc())
    ).scalars().first()

    # Refresh older highlights on request. Only replace the payload we scored.
    if row is not None and request.method == "PATCH":
        previous = row.alignment_data
        upgraded = upgrade_saved_alignment(previous, src_lang, tgt_lang)
        if upgraded is not previous:
            db.execute(
                update(PageTranslation)
                .where(PageTranslation.id == row.id, PageTranslation.alignment_data == previous)
                .values(alignment_data=upgraded)
                .execution_options(synchronize_session=False)
            )
            db.commit()
            db.refresh(row)
    return PageTranslationResponse(
        page_translation=_serialize_page_translation(row) if row else None, refresh_personal=refresh_personal
    )

# -------------------------
# POST: /api/page_translations
# -- Save page translation for source/target language pair
# -------------------------
@router.post("")
def save_page_translation(
    req: SavePageTranslationRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> PageTranslationResponse:
    _assert_page_access(db, user, req.document_page_id)

    # -------------------------
    # Check if page translation exists
    # -------------------------
    row = db.execute(
        select(PageTranslation)
        .where(
            PageTranslation.document_page_id == req.document_page_id,
            PageTranslation.src_lang == req.src_lang,
            PageTranslation.tgt_lang == req.tgt_lang,
        )
        .order_by(PageTranslation.id.desc())
    ).scalars().first()

    try:
        # -------------------------
        # Save new page translation
        # -------------------------
        if row is None:
            row = PageTranslation(
                document_page_id=req.document_page_id,
                src_lang=req.src_lang,
                tgt_lang=req.tgt_lang,
                translated_text=req.translated_text,
                alignment_data=req.alignment_data,
            )
            db.add(row)
            db.flush()
            db.commit()
            db.refresh(row)

            return PageTranslationResponse(page_translation=_serialize_page_translation(row))
        
        # -------------------------
        # Return existing page translation
        # -------------------------
        else:
            return PageTranslationResponse(page_translation=_serialize_page_translation(row))

    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save page translation: {str(e)}",
        )

    
