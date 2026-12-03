import unittest
from dataclasses import replace
from io import BytesIO
from unittest.mock import patch

from fastapi import UploadFile

from sqlalchemy import Integer, JSON, MetaData, create_engine
from sqlalchemy.orm import Session

from api.database.models import (
    AppUser, Document, DocumentImage, DocumentPage, DocumentPageBlock,
    DocumentSection, PageTranslation, UserDocuments,
)
from api.parsing.epub import EpubBlock, EpubDocument, EpubImage, EpubSection
from api.routes.documents import create_document_with_file, load_document, load_image


class EpubReuploadTests(unittest.TestCase):
    def test_exact_reupload_fills_image_gaps_once(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        schema = MetaData()
        for model in (AppUser, Document, DocumentImage, DocumentPage, DocumentPageBlock,
                      DocumentSection, PageTranslation, UserDocuments):
            table = model.__table__.to_metadata(schema)
            # SQLite autoincrements INTEGER primary keys and stores JSON as text.
            table.c.id.type = Integer()
        schema.tables["page_translations"].c.alignment_data.type = JSON()
        schema.create_all(engine)
        db = Session(engine)
        self.addCleanup(db.close)
        user = AppUser(clerk_user_id="reader")
        db.add(user)
        db.flush()

        image = EpubImage("images/one.jpg", "images/one.jpg", "image/jpeg", 3, b"one")
        figure = EpubBlock(type="image", image_key=image.image_key, alt="One")
        paragraph = EpubBlock(type="text", tag="p", text="A paragraph.")
        section = EpubSection("Chapter", "text/one.xhtml", None, "one", (figure, paragraph, figure))
        book = EpubDocument("Book", None, "en", sections=[section], images={image.image_key: image})

        parser_patch = patch("api.routes.documents.EpubParser.build_document")
        parser = parser_patch.start()
        self.addCleanup(parser_patch.stop)

        def upload(parsed, file_bytes):
            parser.return_value = parsed
            file = UploadFile(BytesIO(file_bytes), filename="book.epub")
            return create_document_with_file("Book", "en", file, db, user)

        # Old imports retained the text at index 1 and skipped both image rows.
        document_id = upload(replace(book, images={}), b"original file").document_id
        old_page = load_document(document_id, db, user).pages[0]
        self.assertEqual([b.block_index for b in old_page.blocks], [1])
        self.assertEqual(upload(book, b"different edition").document_id, document_id)
        self.assertEqual(load_document(document_id, db, user).images, [])

        repaired = upload(book, b"original file")
        self.assertEqual(repaired.document_id, document_id)
        restored = load_document(document_id, db, user)
        page = restored.pages[0]
        self.assertEqual(page.id, old_page.id)
        self.assertEqual(page.blocks[1], old_page.blocks[0])
        self.assertEqual([b.block_index for b in page.blocks], [0, 1, 2])
        self.assertEqual(len(restored.images), 1)
        image_id = restored.images[0].id
        self.assertEqual([b.document_image_id for b in page.blocks], [image_id, None, image_id])
        self.assertEqual(load_image(document_id, image_id, db, user).body, image.data)
        self.assertEqual(repaired.reader.images, restored.images)
        parser.reset_mock()
        self.assertEqual(upload(book, b"original file"), repaired)
        parser.assert_not_called()
        self.assertEqual(load_document(document_id, db, user), restored)
