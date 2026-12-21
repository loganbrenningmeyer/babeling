"""Published catalog metadata for shared reader documents."""
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Text, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from api.database.db import Base


class CatalogBook(Base):
    __tablename__ = "catalog_books"

    book_id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(Text)
    original_lang: Mapped[str] = mapped_column(Text)
    form: Mapped[str | None] = mapped_column(Text, deferred=True)
    original_genres: Mapped[list[str] | None] = mapped_column(ARRAY(Text).with_variant(JSON(), "sqlite"), deferred=True)
    genres: Mapped[list[str]] = mapped_column(ARRAY(Text))
    cover_path: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    build_signature: Mapped[str] = mapped_column(Text)
    catalog_release: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def has_catalog_form(db):
    # Compatibility while the API and publisher run against pre-migration databases.
    from sqlalchemy import inspect
    return any(c["name"] == "form" for c in inspect(db.connection()).get_columns("catalog_books"))


class CatalogEdition(Base):
    __tablename__ = "catalog_editions"

    book_id: Mapped[str] = mapped_column(ForeignKey("catalog_books.book_id"), primary_key=True)
    lang: Mapped[str] = mapped_column(Text, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    display_title: Mapped[str] = mapped_column(Text)


class CatalogLanguagePair(Base):
    __tablename__ = "catalog_language_pairs"
    __table_args__ = (
        ForeignKeyConstraint(["book_id", "reading_lang"], ["catalog_editions.book_id", "catalog_editions.lang"]),
        ForeignKeyConstraint(["book_id", "reference_lang"], ["catalog_editions.book_id", "catalog_editions.lang"]),
        CheckConstraint("reading_lang <> reference_lang", name="ck_catalog_distinct_languages"),
    )

    book_id: Mapped[str] = mapped_column(Text, primary_key=True)
    reading_lang: Mapped[str] = mapped_column(Text, primary_key=True)
    reference_lang: Mapped[str] = mapped_column(Text, primary_key=True)


class CatalogPreviousEdition(Base):
    """Previously published document IDs retained for saved readers and their bookmarks."""
    __tablename__ = "catalog_previous_editions"

    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("catalog_books.book_id"))
    lang: Mapped[str] = mapped_column(Text)


def reader_catalog_editions():
    return select(CatalogEdition.book_id, CatalogEdition.lang, CatalogEdition.document_id).union(
        select(CatalogPreviousEdition.book_id, CatalogPreviousEdition.lang, CatalogPreviousEdition.document_id)
    ).subquery()


def reader_edition_title(document):
    """Resolve current and bookmarked publications to their curated edition title."""
    editions = reader_catalog_editions()
    title = (
        select(CatalogEdition.display_title)
        .select_from(editions)
        .join(CatalogEdition, (CatalogEdition.book_id == editions.c.book_id)
              & (CatalogEdition.lang == editions.c.lang))
        .where(editions.c.document_id == document.id)
        .correlate(document)
        .order_by(editions.c.book_id, editions.c.lang)
        .limit(1)
        .scalar_subquery()
    )
    return func.coalesce(title, document.title)
