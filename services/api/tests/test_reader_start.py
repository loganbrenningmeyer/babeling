import json
from io import BytesIO
import pymupdf
import unittest
from unittest.mock import patch

from fastapi import HTTPException, UploadFile
from sqlalchemy import Integer, JSON, MetaData, create_engine
from sqlalchemy.orm import Session

from api.database.models import (
    AppUser, CatalogBook, CatalogEdition, Document, DocumentImage, DocumentPage, DocumentPageBlock,
    DocumentSection, EditorialCover, PageTranslation, UserDocuments,
)
from api.database.models.catalog import CatalogPreviousEdition
from api.routes import documents
from api.schemas.documents import DocumentTextSaveRequest


class ReaderStartTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        schema = MetaData()
        for model in (AppUser, Document, DocumentImage, DocumentPage, DocumentPageBlock,
                      DocumentSection, PageTranslation, UserDocuments):
            table = model.__table__.to_metadata(schema)
            table.c.id.type = Integer()
        schema.tables["page_translations"].c.alignment_data.type = JSON()
        CatalogBook.__table__.to_metadata(schema).c.genres.type = JSON()
        CatalogEdition.__table__.to_metadata(schema)
        CatalogPreviousEdition.__table__.to_metadata(schema)
        EditorialCover.__table__.to_metadata(schema)
        schema.create_all(engine)

        self.engine = engine
        self.schema = schema

    def test_pdf_upload_reopens_page_artwork_with_document_permissions(self):
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((40,40), "One.")
            pdf.new_page().insert_text((40,40), "Two.", fontname="hebo")
            source = pdf.tobytes()
        with Session(self.engine) as db:
            owner, other = (AppUser(clerk_user_id=name) for name in ("owner","other"))
            db.add_all([owner,other])
            db.flush()
            def upload():
                return documents.create_document_with_file("Paper","en", UploadFile(BytesIO(source),filename="paper.pdf"),db,owner)
            first = upload()
            self.assertEqual(upload().document_id, first.document_id)
            corrected = documents.create_document_with_file("Paper", "fr", UploadFile(BytesIO(source), filename="paper.pdf"), db, owner)
            self.assertNotEqual(corrected.document_id, first.document_id)
            self.assertEqual(corrected.reader.src_lang, "fr")
            second = documents.load_document(first.document_id, db, owner, page_number=2).pages[0]
            self.assertNotEqual(first.reader.pages[0].pdf_layout_id,second.pdf_layout_id)
            asset = documents.load_image(first.document_id, second.pdf_layout_id, db, owner)
            layout = json.loads(asset.body)
            self.assertEqual(layout["regions"][0]["text"],second.src_text)
            self.assertTrue(layout["regions"][0]["bold"])
            self.assertTrue(layout["background"].startswith("data:image/png;base64,"))
            with self.assertRaises(HTTPException) as denied:
                documents.load_image(first.document_id,second.pdf_layout_id,db,other)
            self.assertEqual(denied.exception.status_code,404)

    def test_upload_handoff_and_page_reads_share_ids_and_enforce_membership(self):
        schema = self.schema
        with Session(self.engine) as db:
            reader = AppUser(clerk_user_id="reader")
            second_reader = AppUser(clerk_user_id="second")
            db.add_all([reader, second_reader])
            db.flush()
            req = DocumentTextSaveRequest(title="Book", src_lang="fr", text="One.\n\nTwo.")
            with patch.object(documents, "get_segmenter") as segmenter:
                segmenter.return_value.split_pages.return_value = ["One.", "Two."]
                uploaded = documents.split_and_save(req, db, reader)
                doc_id = uploaded.document_id
                self.assertEqual(uploaded.reader.total_pages, 2)
                full = documents.load_document(doc_id, db, reader)
                self.assertEqual(uploaded.reader.pages, full.pages[:1])
                self.assertEqual(uploaded.reader.pages[0].blocks[0].text, "One.")
                second = documents.load_document(doc_id, db, reader, page_number=2)
                self.assertEqual(second.pages, full.pages[1:])
                self.assertEqual(documents.load_document(doc_id, db, reader, page_number=999), second)

                with self.assertRaises(HTTPException) as denied:
                    documents.load_document(doc_id, db, second_reader, page_number=1)
                self.assertEqual(denied.exception.status_code, 404)
                self.assertEqual(documents.split_and_save(req, db, reader), uploaded)
                segmenter.assert_called_once()
                independent = documents.split_and_save(req, db, second_reader)
                self.assertNotEqual(independent.document_id, doc_id)
                self.assertEqual(independent.reader.total_pages, full.total_pages)

                self.assertIsNone(full.original_lang)
                self.assertIsNone(full.catalog_book_id)
                db.execute(schema.tables["catalog_books"].insert().values(
                    book_id="dracula", title="Dracula", author="Bram Stoker",
                    original_lang="en", genres=[], build_signature="test",
                ))
                db.add(CatalogEdition(book_id="dracula", lang="fr", document_id=doc_id,
                                      display_title="Dracula (français)"))
                db.flush()
                edition = documents.load_document(doc_id, db, reader, page_number=2)
                self.assertEqual(edition.catalog_book_id, "dracula")
                self.assertEqual(edition.title, "Dracula (français)")
                cached = full.model_dump()
                cached["sections"] = [dict(id=1, title="Book", depth=0, parent_section_id=None,
                                           order_index=0, first_page_number=1, last_page_number=1)]
                with patch.object(documents, "saved_bucket_document", return_value=cached):
                    opened = documents.load_document(doc_id, db, reader)
                    self.assertEqual(opened.title, edition.title)
                    self.assertEqual(opened.sections[0].title, edition.title)
                    membership = db.query(UserDocuments).filter_by(document_id=doc_id, user_id=reader.id).one()
                    membership.custom_title = "My copy"
                    self.assertEqual(documents.load_document(doc_id, db, reader).title, "My copy")
                self.assertEqual(documents.load_document(doc_id, db, reader).title, "My copy")
                self.assertEqual(edition.src_lang, "fr")
                self.assertEqual(edition.original_lang, "en")

                doc = db.get(Document, doc_id)
                self.assertIsNone(doc.cover_url)
                original = DocumentImage(document_id=doc_id, image_key="cover.jpg", href="cover.jpg",
                                         media_type="image/jpeg", byte_length=3,
                                         content_sha256="b" * 64, data=b"jpg")
                db.add(original)
                db.flush()
                doc.cover_image_id = original.id
                self.assertEqual(doc.cover_url, f"/api/documents/{doc_id}/images/{original.id}")
                cover = EditorialCover(id="a" * 64, data=b"art")
                db.add(cover)
                doc.editorial_cover_id = cover.id
                db.flush()
                loaded = documents.load_document(doc_id, db, reader)
                self.assertEqual(loaded.cover_url, EditorialCover.url(cover.id))
                self.assertEqual(loaded.cover_image_id, original.id)
