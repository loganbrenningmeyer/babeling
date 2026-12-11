import unittest

from sqlalchemy import Integer, JSON, MetaData, create_engine, select
from sqlalchemy.orm import Session

from api.database.models import (
    AppUser, CatalogBook, CatalogEdition, CatalogLanguagePair, Document, DocumentImage,
    DocumentReadProgress, EditorialCover, UserDocuments,
)
from api.database.models.catalog import CatalogPreviousEdition
from api.routes.catalog import OpenEdition, catalog_library, open_edition
from api.routes.documents import save_study_direction
from api.schemas.documents import DocumentStudyDirection


class SharedCatalogBookmarkTest(unittest.TestCase):
    def test_reverse_open_resumes_page_and_preserves_other_pair_orientation(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        schema = MetaData()
        for model in (AppUser, Document, DocumentImage, UserDocuments, DocumentReadProgress,
                      CatalogBook, CatalogEdition, CatalogPreviousEdition, CatalogLanguagePair, EditorialCover):
            table = model.__table__.to_metadata(schema)
            if "id" in table.c and model is not EditorialCover:
                table.c.id.type = Integer()
        schema.tables["catalog_books"].c.genres.type = JSON()
        schema.create_all(engine)
        with Session(engine) as db:
            user = AppUser(clerk_user_id="reader")
            db.add(user)
            db.execute(schema.tables["catalog_books"].insert().values(book_id="perrault", title="Contes", author="Perrault",
                                          original_lang="fr", genres=[], build_signature="test"))
            docs = {}
            for lang in ("fr", "en", "de"):
                doc = Document(title="Contes", src_text=lang, src_text_hash=lang, src_lang=lang,
                               source_kind="txt", total_pages=50)
                db.add(doc)
                db.flush()
                docs[lang] = doc.id
                db.add(CatalogEdition(book_id="perrault", lang=lang, document_id=doc.id, display_title="Contes"))
            for reading, reference in (("fr", "en"), ("en", "fr"), ("fr", "de")):
                db.add(CatalogLanguagePair(book_id="perrault", reading_lang=reading, reference_lang=reference))
            db.commit()

            def open_pair(study, reference):
                return open_edition("perrault", OpenEdition(reading=study, reference=reference), db, user)

            open_pair("fr", "en")
            progress = db.scalars(select(DocumentReadProgress)).one()
            progress.current_page_number = 37
            db.commit()
            self.assertEqual(open_pair("en", "fr"), {"documentId": docs["fr"], "page": 37, "target": "en"})
            self.assertEqual(catalog_library(db, user)["perrault"]["en"], {"reference": "fr", "page": 37})
            open_pair("fr", "de")
            save_study_direction(docs["fr"], DocumentStudyDirection(tgt_lang="en", study_original=False), db, user)
            self.assertEqual(db.scalars(select(UserDocuments)).one().study_directions, {"en": False, "de": True})
            self.assertEqual(sorted((r.tgt_lang, r.current_page_number) for r in db.scalars(select(DocumentReadProgress))),
                             [("de", 1), ("en", 37)])

            # Repagination publishes a new French document, but the saved page
            # still belongs to the old one in either reading orientation.
            replacement = Document(title="Contes", src_text="new", src_text_hash="new", src_lang="fr",
                                   source_kind="txt", total_pages=53)
            db.add(replacement)
            db.flush()
            db.get(CatalogEdition, ("perrault", "fr")).document_id = replacement.id
            db.add(CatalogPreviousEdition(book_id="perrault", lang="fr", document_id=docs["fr"]))
            db.commit()
            self.assertEqual(open_pair("en", "fr"), {"documentId": docs["fr"], "page": 37, "target": "en"})
            self.assertEqual(catalog_library(db, user)["perrault"]["en"]["page"], 37)


            # A guest reading the replacement must save their selected words on
            # the current document, even with older progress in the same pair.
            guest_choice = OpenEdition(reading="fr", reference="en", published_document_id=replacement.id)
            self.assertEqual(open_edition("perrault", guest_choice, db, user),
                             {"documentId": replacement.id, "page": 1, "target": "en"})
