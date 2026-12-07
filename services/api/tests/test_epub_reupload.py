import unittest
from dataclasses import replace
from io import BytesIO
from unittest.mock import patch

from ebooklib import epub
from fastapi import HTTPException, UploadFile

from sqlalchemy import Integer, JSON, MetaData, create_engine
from sqlalchemy.orm import Session

from api.database.models import (
    AppUser, CatalogBook, CatalogEdition, Document, DocumentImage, DocumentPage, DocumentPageBlock,
    DocumentSection, EditorialCover, PageTranslation, UserDocuments,
)
from api.database.models.catalog import CatalogPreviousEdition
from api.parsing.epub import EpubBlock, EpubDocument, EpubImage, EpubSection
from api.routes.documents import create_document_with_file, load_document, load_image


class EpubReuploadTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        schema = MetaData()
        for model in (AppUser, Document, DocumentImage, DocumentPage, DocumentPageBlock,
                      DocumentSection, PageTranslation, UserDocuments):
            table = model.__table__.to_metadata(schema)
            # SQLite autoincrements INTEGER primary keys and stores JSON as text.
            table.c.id.type = Integer()
        schema.tables["page_translations"].c.alignment_data.type = JSON()
        CatalogBook.__table__.to_metadata(schema).c.genres.type = JSON()
        CatalogEdition.__table__.to_metadata(schema)
        CatalogPreviousEdition.__table__.to_metadata(schema)
        EditorialCover.__table__.to_metadata(schema)
        schema.create_all(engine)
        self.catalog_books = schema.tables["catalog_books"]
        db = Session(engine)
        self.addCleanup(db.close)
        user = AppUser(clerk_user_id="reader")
        db.add(user)
        db.flush()

        self.db, self.user = db, user

    def test_reader_groups_split_files_and_recovers_introduction_heading(self):
        def section(number, title, blocks, fragment=None):
            return EpubSection(title, f"index_split_{number:03}.html", fragment, str(number),
                               tuple(EpubBlock(type="text", tag=t, text=v) for t, v in blocks))

        book = EpubDocument("Sample", "Author", "en", sections=[
            section(0, "Introduction by Author", [("p", "Author"), ("p", "Sample")], "missing"),
            section(1, "index split 001", [("p", "Contents")]),
            section(2, "index split 002", [("h2", "Introduction"), ("h3", "Author")]),
            section(3, "index split 003", [("p", "More introduction.")]),
            section(4, "Book One", [("h2", "Book One")]),
            section(5, "index split 005", [("p", "A continuation.")]),
            section(7, "index split 007", [("p", "Unlabelled material.")]),
        ])
        with patch("api.routes.documents.EpubParser.build_document", return_value=book):
            imported = create_document_with_file("Sample", "en", UploadFile(BytesIO(b"split"), filename="test.epub"),
                                                 self.db, self.user)
        full = load_document(imported.document_id, self.db, self.user)
        self.assertEqual([(s.title, s.first_page_number, s.last_page_number) for s in full.sections], [
            ("Sample", 1, 1), ("Contents", 2, 2), ("Introduction by Author", 3, 4),
            ("Book One", 5, 6), ("Page 7", 7, 7),
        ])
        saved = self.db.query(DocumentPage).filter_by(page_number=6).one()
        single = load_document(imported.document_id, self.db, self.user, page_number=6)
        self.assertEqual(single.sections, full.sections)
        self.assertEqual(single.pages, [full.pages[5]])
        self.assertEqual((single.pages[0].id, single.pages[0].section_id, single.pages[0].section_page_index),
                         (saved.id, full.sections[3].id, 1))
        self.assertNotEqual(saved.section_id, full.sections[3].id)

    def test_exact_reupload_repairs_linked_part_title_in_place(self):
        book = epub.EpubBook()
        book.set_identifier("test-parts")
        book.set_title("Book")
        book.set_language("en")
        part = epub.EpubHtml(uid="part", file_name="publisher_p01.xhtml", title="Part One")
        part.content = "<h1>Part One</h1>"
        chapter = epub.EpubHtml(uid="chapter", file_name="chapter.xhtml", title="First chapter")
        chapter.content = "<p>Chapter text.</p>"
        for item in (part, chapter, epub.EpubNcx()):
            book.add_item(item)
        book.spine = [part, chapter]
        book.toc = [(epub.Section("Part One", href=part.file_name), [chapter])]
        data = BytesIO()
        epub.write_epub(data, book)
        def upload():
            file = UploadFile(BytesIO(data.getvalue()), filename="book.epub")
            return create_document_with_file("Book", "en", file, self.db, self.user)

        original = upload()
        parent, child = self.db.query(DocumentSection).order_by(DocumentSection.order_index).all()
        self.assertEqual((parent.title, child.parent_section_id, child.depth), ("Part One", parent.id, 1))
        parent.title = "publisher p01"
        self.db.commit()
        with patch("api.routes.documents.EpubParser.build_document") as rebuild:
            self.assertEqual(upload(), original)
            rebuild.assert_not_called()
        self.assertEqual(parent.title, "Part One")

    def test_exact_reupload_restores_legacy_display_only_on_matching_layout(self):
        book = epub.EpubBook()
        book.set_identifier("poem")
        book.set_title("Verse")
        book.set_language("en")
        chapter = epub.EpubHtml(uid="story", file_name="story.xhtml", title="Story")
        sheet = epub.EpubItem(uid="sheet", file_name="style.css", media_type="text/css",
                             content=(b".center {text-align:center}.poem .i2 {margin-left:2em;display:block}"
                                      b".chapter {text-indent:4em}.chapter > p {margin:0}"
                                      b".chapter > h2+p {text-indent:0}"))
        book.add_item(sheet)
        chapter.add_link(href="style.css", rel="stylesheet", type="text/css")
        chapter.content = ('<p class="center">Moral</p>'
                           '<div class="poem"><i><span>First line</span><br/>'
                           '<span class="i2">Second line</span></i></div>'
                           '<div class="chapter"><h2>Chapter one</h2><p>The opener.</p>'
                           '<p>Second paragraph.</p><p>Third paragraph.</p></div>')
        book.add_item(chapter)
        book.add_item(epub.EpubNcx())
        book.spine = [chapter]
        book.toc = [chapter]
        data = BytesIO()
        epub.write_epub(data, book)

        def upload():
            return create_document_with_file("Verse", "en", UploadFile(BytesIO(data.getvalue()),
                                             filename="verse.epub"), self.db, self.user)

        imported = upload()
        document = self.db.get(Document, imported.document_id)
        rows = self.db.query(DocumentPageBlock).order_by(DocumentPageBlock.block_index).all()
        self.assertEqual(rows[0].display, {"align": "center"})
        self.assertEqual(rows[1].display["runs"][1], {
            "text": "Second line", "italic": True, "breaks": 1, "indent": 2,
        })
        document.epub_display_version = None
        for row in rows:
            row.display = None
        rows[1].text = "Legacy extraction"
        self.db.commit()
        with self.assertRaises(HTTPException) as failed:
            upload()
        self.assertEqual(failed.exception.status_code, 409)
        self.assertIsNone(rows[0].display)
        rows[1].text = "First line Second line"
        self.db.commit()
        self.assertEqual(upload(), imported)
        self.assertEqual(document.epub_display_version, 2)

        # Re-upload the same bytes over a version-one library entry.
        document.epub_display_version = 1
        for row in rows[3:]:
            row.display = None
        self.db.commit()
        self.assertEqual(upload(), imported)
        self.assertEqual([row.display["paragraph"] for row in rows[3:]], [
            {"indent": indent, "before": "tight", "after": "tight"}
            for indent in ("0", "1.25em", "1.25em")
        ])
        self.assertEqual(document.epub_display_version, 2)

        # A published edition may point to a previously uploaded document.
        # Its formatting must stay under the catalog publication workflow.
        self.db.execute(self.catalog_books.insert().values(
            book_id="verse", title="Verse", author="Poet", original_lang="en", genres=[], build_signature="release",
        ))
        self.db.add(CatalogEdition(book_id="verse", lang="en", document_id=document.id, display_title="Verse"))
        document.epub_display_version = None
        rows[1].display = None
        self.db.commit()
        with patch("api.routes.documents.EpubParser.build_document") as rebuild:
            self.assertEqual(upload().document_id, document.id)
            rebuild.assert_not_called()
        self.assertIsNone(rows[1].display)

    def test_exact_reupload_fills_image_gaps_once(self):
        db, user = self.db, self.user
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
        with patch("api.routes.documents.EpubParser.read_cover", return_value=None):
            self.assertEqual(upload(book, b"original file"), repaired)
        parser.assert_not_called()
        self.assertEqual(load_document(document_id, db, user), restored)

    def test_legacy_cover_metadata_is_saved_and_repaired_on_exact_reupload(self):
        book = epub.EpubBook()
        book.set_identifier("legacy-cover")
        book.set_title("Book")
        book.set_language("en")
        book.add_metadata("OPF", "meta", "", {"name": "cover", "content": "jacket"})
        book.add_item(epub.EpubImage(uid="jacket", file_name="images/front.jpg",
                                    media_type="image/jpeg", content=b"jacket bytes"))
        chapter = epub.EpubHtml(uid="chapter", file_name="chapter.xhtml", title="Chapter")
        chapter.content = "<p>Chapter text.</p>"
        book.add_item(chapter)
        book.add_item(epub.EpubNcx())
        book.spine = [chapter]
        book.toc = [chapter]
        data = BytesIO()
        epub.write_epub(data, book)

        def upload():
            file = UploadFile(BytesIO(data.getvalue()), filename="book.epub")
            return create_document_with_file("Book", "en", file, self.db, self.user)

        original = upload()
        image_id = original.reader.cover_image_id
        self.assertIsNotNone(image_id)
        self.assertEqual(load_image(original.document_id, image_id, self.db, self.user).body, b"jacket bytes")
        doc = self.db.get(Document, original.document_id)
        doc.cover_image_id = None
        self.db.commit()

        self.assertEqual(upload(), original)
        self.assertEqual(self.db.query(DocumentImage).count(), 1)
