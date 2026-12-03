import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import Integer, JSON, MetaData, create_engine
from sqlalchemy.orm import Session

from api.database.models import (
    AppUser, Document, DocumentImage, DocumentPage, DocumentPageBlock,
    DocumentSection, PageTranslation, UserDocuments,
)
from api.routes import documents
from api.schemas.documents import DocumentTextSaveRequest


class ReaderStartTest(unittest.TestCase):
    def test_upload_handoff_and_page_reads_share_ids_and_enforce_membership(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        schema = MetaData()
        for model in (AppUser, Document, DocumentImage, DocumentPage, DocumentPageBlock,
                      DocumentSection, PageTranslation, UserDocuments):
            table = model.__table__.to_metadata(schema)
            table.c.id.type = Integer()
        schema.tables["page_translations"].c.alignment_data.type = JSON()
        schema.create_all(engine)

        with Session(engine) as db:
            reader = AppUser(clerk_user_id="reader")
            second_reader = AppUser(clerk_user_id="second")
            db.add_all([reader, second_reader])
            db.flush()
            req = DocumentTextSaveRequest(title="Book", src_lang="en", text="One.\n\nTwo.")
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
                repeated = documents.split_and_save(req, db, second_reader)
                self.assertEqual(repeated, uploaded)
                segmenter.assert_called_once()
