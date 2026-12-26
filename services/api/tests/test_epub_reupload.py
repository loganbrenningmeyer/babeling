import hashlib
import unittest
from dataclasses import replace
from io import BytesIO
from zipfile import ZipFile
from unittest.mock import patch

import pymupdf
from ebooklib import epub
from fastapi import HTTPException, UploadFile

from sqlalchemy import Integer, JSON, MetaData, create_engine
from sqlalchemy.orm import Session

from api.database.models import (
    AppUser, CatalogBook, CatalogEdition, Document, DocumentImage, DocumentPage, DocumentPageBlock,
    DocumentSection, EditorialCover, PageTranslation, UserDocuments,
)
from api.database.models import DocumentReadProgress, GlossaryItem
from api.database.models.document_read_progress import ReaderPage
from api.routes.read_progress import SaveReadProgressRequest, save_read_progress
from api.routes.library import delete_library_document
from api.database.models.catalog import CatalogLanguagePair, CatalogPreviousEdition
from api.parsing.epub import EpubBlock, EpubDocument, EpubImage, EpubSection
from api.routes.documents import create_document_with_file, load_document, load_image


class EpubReuploadTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        schema = MetaData()
        for model in (AppUser, Document, DocumentImage, DocumentPage, DocumentPageBlock,
                      DocumentSection, PageTranslation, UserDocuments, DocumentReadProgress, GlossaryItem):
            table = model.__table__.to_metadata(schema)
            # SQLite autoincrements INTEGER primary keys and stores JSON as text.
            table.c.id.type = Integer()
        ReaderPage.__table__.to_metadata(schema).c.alignment_data.type = JSON()
        for column in ("examples", "context_alignment"):
            schema.tables["glossary_items"].c[column].type = JSON()
        schema.tables["page_translations"].c.alignment_data.type = JSON()
        CatalogBook.__table__.to_metadata(schema).c.genres.type = JSON()
        CatalogEdition.__table__.to_metadata(schema)
        CatalogLanguagePair.__table__.to_metadata(schema)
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

    def test_missing_fonts_allow_reopen_but_missing_chapter_rejects_import(self):
        book = epub.EpubBook()
        book.set_title("Story")
        book.set_language("en")
        chapter = epub.EpubHtml(title="Start", file_name="start.xhtml")
        chapter.content = "<p>Once upon a time.</p>"
        book.add_item(chapter)
        book.add_item(epub.EpubNcx())
        book.spine = book.toc = [chapter]
        for uid in ("first", "second"):
            book.add_item(epub.EpubItem(uid=uid, file_name=f"Fonts/{uid}.ttf",
                                        media_type="font/ttf", content=b"font"))
        source = BytesIO()
        epub.write_epub(source, book)

        def upload(*missing):
            data = BytesIO()
            with ZipFile(source) as original, ZipFile(data, "w") as output:
                for name in original.namelist():
                    if not name.endswith(missing):
                        output.writestr(name, original.read(name))
            data.seek(0)
            file = UploadFile(data, filename="story.epub")
            return create_document_with_file("Story", "en", file, self.db, self.user)

        with self.assertRaises(HTTPException) as error:
            upload("start.xhtml")
        self.assertEqual(error.exception.status_code, 422)
        result = upload(".ttf")
        self.assertIn("Once upon a time.", result.reader.pages[0].src_text)
        self.assertEqual(upload(".ttf").document_id, result.document_id)

    def test_arabic_epub_and_txt_import_translation_and_reopen(self):
        self._check_personal_import(
            "ar", "ar-EG", "rtl", "api.config.ARABIC_BETA", "it",
            "رسالة قصيرة", ("البداية", "النهاية"),
            "كَتَبَ سامي رسالةً قصيرةً في ٢٠٢٤.", "هل قرأت كتاب Babeling؟",
        )

    def test_korean_epub_and_txt_import_and_reopen_with_arabic(self):
        with patch("api.config.ARABIC_BETA", True):
            self._check_personal_import(
                "ko", "ko-KR", "ltr", "api.config.KOREAN_BETA", "ar",
                "짧은 이야기", ("시작", "끝"),
                "「책을 읽었어요？」라고 물었다.", "KTX가 서울역에 도착했다.",
            )

    def test_japanese_import(self):
        self._check_personal_import(
            "ja", "ja-JP", "ltr", "api.config.JAPANESE_BETA", "en",
            "短い話", ("第一章", "終章"), "東京で本を読んだ。", "「本当？」と聞いた。",
        )

    def _check_personal_import(self, lang, locale, direction, flag, partner,
                               book_title, titles, first, last):
        from api.routes.library import get_library_documents
        from api.routes.documents import DocumentStudyDirection, save_study_direction

        book = epub.EpubBook()
        book.set_title(book_title)
        book.set_language(locale)
        book.set_direction(direction)
        chapters = []
        for name, title, text in [("z", titles[0], first), ("a", titles[1], last)]:
            chapter = epub.EpubHtml(title=title, file_name=f"{name}.xhtml", lang=lang)
            if lang == "ja":
                text = text.replace("東京","<ruby>東京<rp>(</rp><rt>とうきょう</rt><rp>)</rp></ruby>")
            chapter.content = f'<div dir="{direction}"><h1>{title}</h1><p>{text}</p></div>'
            book.add_item(chapter)
            chapters.append(chapter)
        book.add_item(epub.EpubNcx())
        book.spine = book.toc = chapters
        archive = BytesIO()
        epub.write_epub(archive, book)

        for kind, data in [("epub", archive.getvalue()), ("txt", f"{first}\n\n{last}".encode())]:
            with self.subTest(kind=kind):
                def upload():
                    file = UploadFile(BytesIO(data), filename=f"test.{kind.upper()}")
                    return create_document_with_file(book_title, lang, file, self.db, self.user)

                with patch(flag, False), self.assertRaises(HTTPException) as error:
                    upload()
                self.assertEqual(error.exception.status_code, 403)

                with patch(flag, True):
                    result = upload()
                    self.assertEqual(upload().document_id, result.document_id)
                    doc = self.db.get(Document, result.document_id)
                    self.assertEqual((doc.src_lang, doc.source_kind), (lang, kind))
                    self.assertLess(doc.src_text.index(first), doc.src_text.index(last))
                    if kind == "epub":
                        self.assertEqual(doc.source_file_language, locale)
                        self.assertEqual(doc.total_pages, 2)
                    progress = SaveReadProgressRequest(document_id=doc.id, tgt_lang=partner, current_page_number=doc.total_pages)
                    save_read_progress(progress, self.db, self.user)
                    save_study_direction(doc.id, DocumentStudyDirection(
                        tgt_lang=partner, study_original=True), self.db, self.user)

                with patch(flag, False):
                    self.assertEqual(load_document(doc.id, self.db, self.user).src_lang, lang)
                    save_read_progress(progress, self.db, self.user)
                    library = get_library_documents(self.db, self.user, preview=True)
                    item = next(d for d in library.documents if d.id == doc.id)
                    self.assertEqual(item.source_kind, kind)
                    self.assertEqual(item.bookmarks[0].page, doc.total_pages)
                    self.assertTrue(item.bookmarks[0].study_original)
                    with self.assertRaises(HTTPException) as error:
                        save_read_progress(progress.model_copy(update={"tgt_lang": "es"}), self.db, self.user)
                    self.assertEqual(error.exception.status_code, 403)

    def test_gutenberg_footer_only_toc_keeps_arabic_work_before_license(self):
        # Project Gutenberg 43007 has no chapter anchors, only a license link.
        book = epub.EpubBook()
        book.set_language("ar")
        book.set_title("كتاب")
        chapter = epub.EpubHtml(title="كتاب", file_name="body.xhtml")
        chapter.content = """
            <div id="pg-header" class="pg-boilerplate"><p>Header</p></div>
            <p dir="rtl">هذه قصة قصيرة.</p>
            <h2 id="pg-footer-heading">License</h2><p>Rights</p>
        """
        book.add_item(chapter)
        book.add_item(epub.EpubNcx())
        book.spine = [chapter]
        book.toc = [epub.Link("body.xhtml#pg-footer-heading", "License", "license")]
        archive = BytesIO()
        epub.write_epub(archive, book)
        from api.parsing.epub import EpubParser
        pages = EpubParser().build_document(epub_bytes=archive.getvalue()).build_pages()
        self.assertEqual(pages[0].get_page_text(), "هذه قصة قصيرة.")
        self.assertIn("Rights", pages[1].get_page_text())

    def test_corrected_source_language_is_preserved_for_each_upload_format(self):
        text = "The original English book has an introduction and several chapters."
        book = epub.EpubBook()
        book.set_title("Sample")
        book.set_language("en-US")
        chapter = epub.EpubHtml(title="Introduction", file_name="chapter.xhtml")
        chapter.content = f"<p>{text}</p>"
        book.add_item(chapter)
        book.add_item(epub.EpubNcx())
        book.spine = [chapter]
        book.toc = [chapter]
        archive = BytesIO()
        epub.write_epub(archive, book)
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((30, 50), text)
            pdf_bytes = pdf.tobytes()

        for extension, data in [("epub", archive.getvalue()), ("pdf", pdf_bytes), ("txt", text.encode())]:
            with self.subTest(extension=extension):
                def upload(language):
                    file = UploadFile(BytesIO(data), filename=f"test.{extension}")
                    return create_document_with_file("Sample", language, file, self.db, self.user)

                wrong = upload("fr")
                if extension == "epub":
                    # Reproduce the old file-only identity of a mislabeled upload.
                    from api.routes.documents import _personal_hash
                    old = self.db.get(Document, wrong.document_id)
                    old.source_file_hash = _personal_hash(self.user.id, hashlib.sha256(data).hexdigest())
                    self.db.commit()
                    self.assertEqual(upload("fr").document_id, wrong.document_id)
                corrected = upload("en")
                self.assertNotEqual(wrong.document_id, corrected.document_id)
                self.assertEqual(upload("en").document_id, corrected.document_id)
                self.assertEqual(self.db.get(Document, wrong.document_id).src_lang, "fr")
                self.assertEqual(corrected.reader.src_lang, "en")
                saved = load_document(corrected.document_id, self.db, self.user)
                self.assertEqual(saved.src_lang, "en")
                with patch("api.config.ARABIC_BETA", True):
                    request = SaveReadProgressRequest(document_id=corrected.document_id, tgt_lang="ar", current_page_number=1)
                    if extension == "pdf":
                        with self.assertRaises(HTTPException) as error:
                            save_read_progress(request, self.db, self.user)
                        self.assertEqual(error.exception.status_code, 422)
                    else:
                        self.assertEqual(save_read_progress(request, self.db, self.user).tgt_lang, "ar")
                self.assertIn("original English", self.db.get(Document, corrected.document_id).src_text)

    def test_delete_shared_legacy_upload_and_reparse_identical_file(self):
        db, user = self.db, self.user
        other = AppUser(clerk_user_id="another-reader")
        db.add(other)
        db.flush()
        data = b"same epub"
        image = EpubImage("pic", "pic", "image/jpeg", 3, b"pic")

        def upload(reader, text):
            section = EpubSection("Chapter", "one.xhtml", None, "one", (
                EpubBlock(type="text", tag="p", text=text), EpubBlock(type="image", image_key="pic"),
            ))
            book = EpubDocument("Book", None, "en", sections=[section], images={"pic": image})
            with patch("api.routes.documents.EpubParser.build_document", return_value=book):
                return create_document_with_file("Book", "en", UploadFile(BytesIO(data), filename="book.epub"),
                                                 db, reader).document_id

        old_id = upload(user, "Old parse.")
        old = db.get(Document, old_id)
        # Before private imports, both library entries referenced one unscoped hash.
        old.source_file_hash = hashlib.sha256(data).hexdigest()
        old.src_text_hash = hashlib.sha256(old.src_text.encode()).hexdigest()
        db.add(UserDocuments(user_id=other.id, document_id=old_id))
        page_id = db.query(DocumentPage.id).filter_by(document_id=old_id).scalar()
        db.add(PageTranslation(document_page_id=page_id, src_lang="en", tgt_lang="fr",
                               translated_text="Old translation", alignment_data={}))
        for reader in (user, other):
            progress = DocumentReadProgress(user_id=reader.id, document_id=old_id, tgt_lang="fr")
            db.add(progress)
            db.flush()
            db.add(ReaderPage(progress_id=progress.id, page_id=page_id, translated_text="Personal translation"))
            db.add(GlossaryItem(user_id=reader.id, document_id=old_id, page_id=page_id, form="Old",
                                gloss="old", explanation="", examples=[], src_lang="en", tgt_lang="fr",
                                par_id=0, sent_id=0, word_id=0, src_sentence="", src_paragraph="",
                                tgt_sentence="", tgt_paragraph="", context_alignment={}))
        db.commit()

        for _ in range(2):
            delete_library_document(old_id, db, user)
        for model in (UserDocuments, DocumentReadProgress, GlossaryItem):
            self.assertEqual([row.user_id for row in db.query(model)], [other.id])
        self.assertEqual(db.query(ReaderPage).count(), 1)
        self.assertEqual(db.query(PageTranslation).count(), 1)
        fresh_id = upload(user, "Corrected parse.")
        self.assertNotEqual(fresh_id, old_id)
        self.assertEqual(db.get(Document, fresh_id).src_text, "Corrected parse.")
        self.assertEqual(db.get(Document, old_id).src_text, "Old parse.")

        delete_library_document(fresh_id, db, other)
        self.assertIsNotNone(db.get(Document, fresh_id))
        delete_library_document(old_id, db, other)
        self.assertIsNone(db.get(Document, old_id))
        for model in (DocumentReadProgress, GlossaryItem, PageTranslation, ReaderPage):
            self.assertEqual(db.query(model).count(), 0)
        delete_library_document(fresh_id, db, user)
        for model in (Document, DocumentPageBlock, DocumentPage, DocumentSection, DocumentImage, UserDocuments):
            self.assertEqual(db.query(model).count(), 0)
        rebuilt = upload(user, "Rebuilt after last removal.")
        self.assertEqual(db.get(Document, rebuilt).src_text, "Rebuilt after last removal.")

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

        with patch("api.config.ARABIC_BETA", True), self.assertRaises(HTTPException) as error:
            save_read_progress(SaveReadProgressRequest(
                document_id=document.id, tgt_lang="ar", current_page_number=1,
            ), self.db, self.user)
        self.assertEqual(error.exception.status_code, 422)

        # The same choice is saved once the book has that pair.
        self.db.add(Document(id=900, title="Verse", src_lang="ar", source_kind="epub", source_file_hash="0", source_filename="v.epub",
                             src_text="", src_text_hash="0", total_pages=1))
        self.db.flush()
        self.db.add(CatalogEdition(book_id="verse", lang="ar", document_id=900, display_title="Verse"))
        self.db.flush()
        self.db.add(CatalogLanguagePair(book_id="verse", reading_lang="en", reference_lang="ar"))
        self.db.commit()
        with patch("api.config.ARABIC_BETA", True):
            save_read_progress(SaveReadProgressRequest(
                document_id=document.id, tgt_lang="ar", current_page_number=1,
            ), self.db, self.user)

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
