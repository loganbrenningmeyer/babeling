import unittest

from ebooklib import epub

from api.parsing.epub import EpubParser


class EpubImageTests(unittest.TestCase):
    def test_chapter_relative_references_share_the_manifest_image(self):
        book = epub.EpubBook()
        chapter = epub.EpubHtml(uid="chapter", file_name="text/chapters/one.xhtml")
        chapter.content = """
            <html><body>
                <p>Before</p>
                <img src="../../images/fig%201.jpg?version=2#detail" alt="Detail"/>
                <p>After</p>
                <img src="/images/fig%201.jpg" alt="Overview"/>
            </body></html>
        """
        book.add_item(chapter)
        key = "images/fig 1.jpg"
        book.add_item(epub.EpubImage(uid="figure", file_name=key, media_type="image/jpeg", content=b"figure"))
        book.spine = [("chapter", "yes")]

        sections, images = EpubParser().get_sections(book)
        blocks = sections[0]["blocks"]
        self.assertEqual([b["type"] for b in blocks], ["text", "image", "text", "image"])
        self.assertEqual([b["image_key"] for b in blocks if b["type"] == "image"], [key, key])
        self.assertEqual(images, {key: {"href": key, "media_type": "image/jpeg", "bytes": b"figure"}})
