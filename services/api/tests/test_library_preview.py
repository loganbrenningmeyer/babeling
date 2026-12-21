import unittest

from sqlalchemy import Integer, JSON, MetaData, create_engine
from sqlalchemy.orm import Session

from api.database.models import (
    AppUser, CatalogBook, Document, DocumentImage, DocumentReadProgress,
    EditorialCover, UserDocuments,
)
from api.database.models.catalog import CatalogEdition, CatalogPreviousEdition
from api.routes.library import get_library_documents


class LibraryPreviewTests(unittest.TestCase):
    def test_preview_preserves_membership_and_bookmarks_without_sending_book(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        schema = MetaData()
        for model in (AppUser, Document, DocumentImage, DocumentReadProgress, UserDocuments):
            model.__table__.to_metadata(schema).c.id.type = Integer()
        for model in (CatalogEdition, CatalogPreviousEdition, EditorialCover, CatalogBook):
            model.__table__.to_metadata(schema)
        schema.tables["catalog_books"].c.genres.type = JSON()
        schema.create_all(engine)
        text = "Un été " * 200
        with Session(engine) as db:
            reader = AppUser(clerk_user_id="reader")
            other = AppUser(clerk_user_id="other")
            doc = Document(title="Test", src_text=text, src_text_hash="hash",
                           src_lang="fr", source_kind="txt", total_pages=5)
            db.add_all([reader, other, doc])
            db.flush()
            db.add_all([
                UserDocuments(user_id=reader.id, document_id=doc.id),
                DocumentReadProgress(user_id=reader.id, document_id=doc.id,
                                     tgt_lang="en", current_page_number=3),
            ])
            db.commit()
            preview, = get_library_documents(db, reader, preview=True).documents
            full, = get_library_documents(db, reader).documents
            self.assertEqual(full.src_text, text)
            self.assertEqual(preview.src_text, text[:160])
            self.assertEqual(preview.bookmarks[0].page, 3)
            self.assertEqual(preview.model_copy(update={"src_text": text}), full)
            self.assertEqual(get_library_documents(db, other, preview=True).documents, [])

            db.execute(schema.tables["catalog_books"].insert().values(
                book_id="letters", title="Letters", original_lang="fr", author="Test",
                genres=[], build_signature="test"))
            db.add(CatalogEdition(book_id="letters", lang="fr", document_id=doc.id,
                                  display_title="Lettres"))
            db.flush()
            edition, = get_library_documents(db, reader, preview=True).documents
            self.assertEqual(edition.title, "Lettres")
            self.assertEqual(edition.catalog_title, "Letters")
            db.query(UserDocuments).filter_by(document_id=doc.id).one().custom_title = "My letters"
            self.assertEqual(get_library_documents(db, reader).documents[0].title, "My letters")
