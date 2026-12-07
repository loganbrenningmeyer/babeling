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

    def test_prose_spacing_hanging_and_verse_exceptions(self):
        book = epub.EpubBook()
        doc = epub.EpubHtml(uid="style", file_name="style.xhtml")
        doc.content = """<html><head><style>
            .chapter {text-indent:2em}
            .chapter p:first-of-type {text-indent:0 !important}
            .spaced {margin-block:1em 2em; text-indent:0}
            .hanging {text-indent:-1.5em; margin:0 .5em}
            .poem p {text-indent:3em}
            .poem span {display:block; text-indent:-2em}
        </style></head><body>
            <div class="chapter"><p style="text-indent:3em">Open</p><p>Continue</p>
            <p class="spaced">Space</p><p class="hanging">Hang</p></div>
            <div class="poem"><p>Verse</p><div><span>One</span><span>Two</span></div></div>
            <p>Plain</p></body></html>"""
        book.add_item(doc)
        book.spine = [("style", "yes")]
        book.toc = [epub.Link("style.xhtml", "Style")]
        sections, _ = EpubParser().get_sections(book)
        display = {b["text"]: b["display"] for b in sections[0]["blocks"]}
        self.assertEqual(display["Open"]["paragraph"], {"indent": "0"})
        self.assertEqual(display["Continue"]["paragraph"], {"indent": "1.25em", "before": "tight", "after": "tight"})
        self.assertEqual(display["Space"]["paragraph"], {"indent": "0", "before": "spaced", "after": "spaced"})
        self.assertEqual(display["Hang"]["paragraph"], {"indent": "-1.5em", "before": "tight", "after": "tight"})
        self.assertEqual(display["Verse"]["paragraph"], {"indent": "3em"})
        self.assertEqual([r["lineIndent"] for r in display["One Two"]["runs"]], ["-2em", "-2em"])
        self.assertIsNone(display["Plain"])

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
