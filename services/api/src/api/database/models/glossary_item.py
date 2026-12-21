from uuid import uuid4
from sqlalchemy import JSON, Index, BigInteger, Integer, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime
from typing import Any

from api.database.db import Base


class GlossaryItem(Base):
    """A saved word with its definition / usage and location in the reader."""

    __tablename__ = "glossary_items"
    __table_args__ = (
        Index("ix_glossary_meaning_lookup", "user_id", "tgt_lang", "pos_lemma"),
        Index("ix_glossary_review_due", "review_due_at"),
    )

    # A meaning lives for as long as any of its contexts, including across books.
    meaning_id: Mapped[str] = mapped_column(Text, nullable=False, default=lambda: str(uuid4()))
    blank_choices: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    review_choices: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    review_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sense_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    # -------------------------
    # Glossary ID / App User ID
    # -------------------------
    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("app_users.id"),
        index=True,
        nullable=False,
    )

    # -------------------------
    # Clicked word info
    # -------------------------
    form: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    pos_form: Mapped[str] = mapped_column(
        Text,
        nullable=True,
    )
    ipa_form: Mapped[str] = mapped_column(
        Text,
        nullable=True,
    )

    # -------------------------
    # Lemma info
    # -------------------------
    lemma: Mapped[str] = mapped_column(
        Text,
        nullable=True,
    )
    pos_lemma: Mapped[str] = mapped_column(
        Text,
        nullable=True,
    )
    ipa_lemma: Mapped[str] = mapped_column(
        Text,
        nullable=True,
    )

    # -------------------------
    # Definition (gloss) / Explanation / Examples
    # -------------------------
    gloss: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    explanation: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    examples: Mapped[list[dict]] = mapped_column(
        JSONB,
        nullable=False,
    )

    # -------------------------
    # Source / target languages
    # -------------------------
    src_lang: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    tgt_lang: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # -------------------------
    # Document -> Word IDs
    # -------------------------
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"),
        index=True,
        nullable=False,
    )
    page_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    par_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    sent_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    word_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # -------------------------
    # Sentence / Paragraph of Clicked Word
    # -------------------------
    src_sentence: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    src_paragraph: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    tgt_sentence: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    tgt_paragraph: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # -------------------------
    # Tokenized alignment snapshot
    # -------------------------
    context_alignment: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    # -------------------------
    # Glossary Item Save Time
    # -------------------------
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
