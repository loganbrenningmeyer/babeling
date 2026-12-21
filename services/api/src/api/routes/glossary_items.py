import sqlite3

from babeling_nlp.learning_target import learning_target, verb_pair
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from api.database.db import get_db
from api.services.review_choices import wake_worker
from api.services.vocabulary import resolve_and_lock
from api.auth.users import get_current_app_user
from api.database.models import (
    AppUser,
    CatalogBook,
    Document,
    DocumentPage,
    GlossaryItem,
    UserDocuments,
)
from api.database.models.catalog import reader_catalog_editions, reader_edition_title
from api.schemas.glossary_items import (
    GlossaryDefinitionData,
    GlossaryUsageData,
    GlossarySaveRequest,
    GlossarySaveResponse,
    GlossaryLoadResponse,
    GlossaryListEntry,
    GlossaryItemsLoadResponse,
    GlossaryDeleteResponse,
)


router = APIRouter(prefix="/glossary_items", tags=["glossary_items"])


def _stable_gloss(db, item):
    if not item.meaning_id:
        return item.gloss
    return db.scalar(select(GlossaryItem.gloss).where(
        GlossaryItem.user_id == item.user_id,
        GlossaryItem.meaning_id == item.meaning_id,
        GlossaryItem.src_lang == item.src_lang,
        func.trim(GlossaryItem.gloss) != "",
    ).order_by(GlossaryItem.id).limit(1)) or item.gloss


def _definition(item, gloss):
    definition = GlossaryDefinitionData.model_validate(item, from_attributes=True)
    definition.gloss = gloss or item.gloss
    alignment = definition.context_alignment
    target = alignment.sentence.tgt
    ids = target.highlighted_local_word_ids
    # Older saves can include a subject or negation in an inflected verb answer.
    # Only adapt the response when the saved lemma identifies one token in both slices.
    if len(ids) != 2 or item.pos_lemma != "verb" or any(
        i < 0 or i >= min(len(target.words), len(target.global_word_ids)) for i in ids
    ):
        return definition
    words = [target.words[i] for i in ids]
    if not verb_pair(words, item.tgt_lang):
        return definition
    try:
        focus = learning_target(words, item.tgt_lang, item.lemma, item.pos_lemma)
    except (OSError, sqlite3.Error, ValueError):
        return definition
    if focus is None or focus[0] != 1:
        return definition
    offset, ipa = focus
    token = target.global_word_ids[ids[offset]]
    slices = [target, alignment.paragraph.tgt]
    if any(token not in part.global_word_ids for part in slices):
        return definition
    for part in slices:
        index = part.global_word_ids.index(token)
        partners = set(part.partner_local_word_ids or []) | set(part.highlighted_local_word_ids)
        part.partner_local_word_ids = sorted(partners - {index})
        part.highlighted_local_word_ids = [index]
    definition.form = words[offset]
    definition.ipa_form = ipa
    definition.pos_form = item.pos_lemma
    return definition


def _bookmark_tokens(definition):
    """The review blank distinguishes a phrase from any of its components."""
    part = definition.context_alignment.sentence.tgt
    ids = part.highlighted_local_word_ids
    if not ids or any(i < 0 or i >= len(part.global_word_ids) for i in ids):
        return (definition.word_id,)
    return tuple(part.global_word_ids[i] for i in ids)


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
        .with_for_update(read=True, of=UserDocuments)
    ).scalar_one_or_none()


# -------------------------
# POST: /api/glossary_items
# -- Save new GlossaryItem to database
# -------------------------
@router.post("")
def save_glossary(
    req: GlossarySaveRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> GlossarySaveResponse:
    # -------------------------
    # 1) Validate document ownership
    # -------------------------
    doc = _get_accessible_document(db, user.id, req.definition.document_id)

    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")

    # -------------------------
    # 2) Validate page belongs to document
    # -------------------------
    page = db.execute(
        select(DocumentPage).where(
            DocumentPage.id == req.definition.page_id,
            DocumentPage.document_id == doc.id,
        )
    ).scalar_one_or_none()

    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")

    # -------------------------
    # 3) Check if bookmark already exists
    # -------------------------
    # A bookmark identifies this word occurrence / target language for this reader.
    user_id = user.id

    tokens = _bookmark_tokens(req.definition)

    def bookmark():
        rows = db.execute(
            select(GlossaryItem).where(
                GlossaryItem.user_id == user_id,
                GlossaryItem.document_id == req.definition.document_id,
                GlossaryItem.page_id == req.definition.page_id,
                GlossaryItem.tgt_lang == req.tgt_lang,
                GlossaryItem.src_sentence == req.definition.src_sentence,
                GlossaryItem.tgt_sentence == req.definition.tgt_sentence,
            )
        ).scalars()
        # Old group saves can have a different anchor from the learned word.
        return next((row for row in rows if _bookmark_tokens(_definition(row, row.gloss)) == tokens), None)

    existing = bookmark()
    if existing is not None:
        return GlossarySaveResponse(
            glossary_item_id=existing.id, meaning_id=existing.meaning_id,
            already_exists=True,
        )

    # -------------------------
    # 4) If validated / new bookmark, create entry
    # -------------------------
    row = GlossaryItem(
        user_id=user.id,
        sense_key=req.definition.sense_key,
        # -- Form (Clicked word)
        form=req.definition.form,
        pos_form=req.definition.pos_form,
        ipa_form=req.definition.ipa_form,
        # -- Lemma
        lemma=req.definition.lemma,
        pos_lemma=req.definition.pos_lemma,
        ipa_lemma=req.definition.ipa_lemma,
        # -- Definition
        gloss=req.definition.gloss,
        # -- Explanation / examples
        explanation=req.usage.explanation,
        examples=[e.model_dump() for e in req.usage.examples],
        # -- Source / target languages
        src_lang=req.src_lang,
        tgt_lang=req.tgt_lang,
        # -- Text IDs
        document_id=req.definition.document_id,
        page_id=req.definition.page_id,
        par_id=req.definition.par_id,
        sent_id=req.definition.sent_id,
        word_id=req.definition.word_id,
        # -- Source / target text
        src_sentence=req.definition.src_sentence,
        src_paragraph=req.definition.src_paragraph,
        tgt_sentence=req.definition.tgt_sentence,
        tgt_paragraph=req.definition.tgt_paragraph,
        # -- Tokenized alignment snapshot
        # Keep highlights usable from the library without reopening the reader page.
        context_alignment=req.definition.context_alignment.model_dump(),
    )

    try:
        row.meaning_id = resolve_and_lock(db, row)
        row.gloss = _stable_gloss(db, row)
        # Classification may have released the original read transaction.
        if not _get_accessible_document(db, user_id, row.document_id) or not db.scalar(
            select(DocumentPage.id).where(DocumentPage.id == row.page_id,
                                          DocumentPage.document_id == row.document_id)
        ):
            raise HTTPException(status_code=404, detail="Page not found")
        existing = bookmark()
        if existing:
            return GlossarySaveResponse(glossary_item_id=existing.id, meaning_id=existing.meaning_id,
                                        already_exists=True)
        row.review_due_at = func.now()
        db.add(row)
        db.commit()
        wake_worker.set()
        db.refresh(row)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to save glossary item"
        )

    return GlossarySaveResponse(
        glossary_item_id=row.id, meaning_id=row.meaning_id,
        already_exists=False,
    )


# -------------------------
# GET: /api/glossary_items
# -- Fetches all glossary items for user
# -------------------------
@router.get("")
def load_glossary(
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> GlossaryItemsLoadResponse:
    editions = reader_catalog_editions()
    catalog_book_id = (
        select(editions.c.book_id)
        .where(editions.c.document_id == Document.id)
        .correlate(Document)
        .order_by(editions.c.book_id)
        .limit(1)
        .scalar_subquery()
    )
    rows = (
        db.execute(
            select(
                GlossaryItem,
                reader_edition_title(Document),
                func.coalesce(func.nullif(CatalogBook.author, ""), Document.source_file_author),
                func.coalesce(CatalogBook.original_lang, Document.src_lang),
            )
            .select_from(GlossaryItem)
            .join(Document, Document.id == GlossaryItem.document_id)
            .outerjoin(CatalogBook, CatalogBook.book_id == catalog_book_id)
            .where(GlossaryItem.user_id == user.id)
            .order_by(GlossaryItem.created_at.desc())
        )
        .all()
    )

    # Choose the first saved wording before the client filters or rotates contexts.
    glosses = {}
    for item, *_ in sorted(rows, key=lambda row: row[0].id):
        if item.meaning_id and item.gloss.strip():
            glosses.setdefault((item.meaning_id, item.src_lang), item.gloss)

    return GlossaryItemsLoadResponse(
        glossary_items=[
            GlossaryListEntry(
                glossary_item_id=item.id,
                meaning_id=item.meaning_id,
                review_pending=item.review_due_at is not None,
                review_choices=item.review_choices if gloss == item.gloss else None,
                blank_choices=item.blank_choices if gloss == item.gloss else None,
                document_title=document_title,
                document_author=document_author,
                document_original_lang=document_original_lang,
                src_lang=item.src_lang,
                tgt_lang=item.tgt_lang,
                definition=_definition(item, gloss),
                usage=GlossaryUsageData(
                    explanation=item.explanation,
                    examples=item.examples,
                ),
                created_at=item.created_at.isoformat(),
            )
            for item, document_title, document_author, document_original_lang in rows
            for gloss in [glosses.get((item.meaning_id, item.src_lang), item.gloss)]
        ]
    )


# -------------------------
# GET: /api/glossary_items/[glossary_item_id]
# -- Fetches glossary_item from database and returns data
# -------------------------
@router.get("/{glossary_item_id}")
def load_glossary_item(
    glossary_item_id: int,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
) -> GlossaryLoadResponse:
    # -------------------------
    # Get GlossaryItem with matching ID
    # -------------------------
    row = db.execute(
        select(GlossaryItem, reader_edition_title(Document).label("document_title"))
        .join(Document, Document.id == GlossaryItem.document_id)
        .where(
            GlossaryItem.id == glossary_item_id,
            GlossaryItem.user_id == user.id,
        )
    ).one_or_none()

    if row is None:
        raise HTTPException(status_code=404, detail="Glossary item not found")
    
    item, document_title = row

    gloss = _stable_gloss(db, item)
    return GlossaryLoadResponse(
        blank_choices=item.blank_choices if gloss == item.gloss else None,
        review_pending=item.review_due_at is not None,
        review_choices=item.review_choices if gloss == item.gloss else None,
        glossary_item_id=item.id,
        meaning_id=item.meaning_id,
        document_title=document_title,
        src_lang=item.src_lang,
        tgt_lang=item.tgt_lang,
        definition=_definition(item, gloss),
        usage=GlossaryUsageData(
            explanation=item.explanation,
            examples=item.examples,
        ),
        created_at=item.created_at.isoformat(),
    )


# -------------------------
# DELETE: /api/glossary_items/[glossary_item_id]
# -- Deletes saved glossary item by ID
# -------------------------
@router.delete("/{glossary_item_id}")
def delete_glossary(
    glossary_item_id: int,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_app_user),
):
    # -------------------------
    # Get glossary item with matching ID
    # -------------------------
    item = db.execute(
        select(GlossaryItem).where(
            GlossaryItem.id == glossary_item_id,
            GlossaryItem.user_id == user.id,
        )
    ).scalar_one_or_none()

    if item is None:
        raise HTTPException(status_code=404, detail="Glossary item not found")

    # -------------------------
    # Delete glossary item by ID
    # -------------------------
    try:
        db.delete(item)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to delete glossary item"
        )

    return GlossaryDeleteResponse(
        glossary_item_id=glossary_item_id,
        ok=True,
    )
