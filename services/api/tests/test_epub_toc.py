import unittest

from ebooklib import epub

from api.parsing.epub import EpubParser


class EpubTocTests(unittest.TestCase):
    def test_unlinked_group_and_parent_sharing_chapter_target(self):
        chapter = epub.Link("one.xhtml#start", "First chapter")
        second = epub.Link("two.xhtml", "Second chapter")
        toc = [(epub.Section("Volume"), [
            (epub.Section("Part", href=chapter.href), [chapter, second]),
        ])]
        rows = EpubParser().flatten_toc(toc)
        self.assertEqual([(r["link"].title, r["parent_key"]) for r in rows], [
            ("First chapter", None), ("Second chapter", "one.xhtml#start"),
        ])

    def test_part_and_chapter_in_one_spine_file(self):
        book = epub.EpubBook()
        doc = epub.EpubHtml(uid="part", file_name="part.xhtml")
        doc.content = '<h1>Part One</h1><h2 id="chapter">Chapter One</h2><p>Chapter text.</p>'
        book.add_item(doc)
        book.spine = [("part", "yes")]
        book.toc = [(epub.Section("Part One", href="part.xhtml"), [
            epub.Link("part.xhtml#chapter", "Chapter One"),
        ])]
        sections, _ = EpubParser().get_sections(book)
        self.assertEqual([(s["title"], [b["text"] for b in s["blocks"]]) for s in sections], [
            ("Part One", ["Part One"]),
            ("Chapter One", ["Chapter One", "Chapter text."]),
        ])

    def test_verse_container_and_hidden_indent_are_not_reader_lines(self):
        book = epub.EpubBook()
        doc = epub.EpubHtml(uid="verse", file_name="verse.xhtml")
        doc.content = ('<div class="stanza"><div>LAURENCIA</div><div>'
                       '<span style="visibility: hidden">Previous speaker</span>'
                       'Señor...</div></div>')
        book.add_item(doc)
        book.spine = [("verse", "yes")]
        book.toc = [epub.Link("verse.xhtml", "Verse")]
        sections, _ = EpubParser().get_sections(book)
        self.assertEqual([b["text"] for b in sections[0]["blocks"]], ["LAURENCIA", "Señor..."])
