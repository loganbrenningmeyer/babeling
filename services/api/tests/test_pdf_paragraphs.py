import unittest

import pymupdf
from api.parsing.pdf import PdfParser


class PdfParagraphTests(unittest.TestCase):
    def test_reflow_and_indent_within_and_across_raw_blocks(self):
        with pymupdf.open() as doc:
            for leading in (14, 24):
                page = doc.new_page()
                page.insert_text((72, 60), "Heading", fontsize=18)
                rows = [
                    (88, "This paragraph begins on an indented line"),
                    (72, "and continues across several lines of text."),
                    (72, "Here is its last line."),
                    (88, "Another paragraph uses the same spacing"),
                    (72, "with its own final line."),
                ]
                for i, (x, text) in enumerate(rows):
                    page.insert_text((x, 100 + i * leading), text, fontsize=12)
            parsed = PdfParser().build_document(pdf_bytes=doc.tobytes())
        for page in parsed.pages:
            self.assertEqual(
                [b.text for b in page.blocks],
                [
                    "Heading",
                    (
                        "This paragraph begins on an indented line and continues across "
                        "several lines of text. Here is its last line."
                    ),
                    "Another paragraph uses the same spacing with its own final line.",
                ],
            )
            self.assertEqual(
                page.get_page_text(), "\n\n".join(b.text for b in page.blocks)
            )

    def test_image_spacing_lists_and_columns_are_boundaries(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            for y, text in [
                (60, "Left column before the figure"),
                (83, "Left column after the figure"),
                (97, "continues here."),
                (129, "A paragraph after extra space."),
                (144, "1. An item in a numbered list"),
                (159, "2. Another item"),
            ]:
                page.insert_text((40, y), text, fontsize=11)
            pixel = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4, 4), False)
            pixel.clear_with(128)
            page.insert_image(pymupdf.Rect(40, 62, 46, 68), pixmap=pixel)
            page.insert_text((320, 175), "Right column", fontsize=11)
            parsed = PdfParser().build_document(pdf_bytes=doc.tobytes())
        blocks = parsed.pages[0].blocks
        self.assertEqual(
            [b.text for b in blocks],
            [
                "Left column before the figure",
                None,
                "Left column after the figure continues here.",
                "A paragraph after extra space.",
                "1. An item in a numbered list",
                "2. Another item",
                "Right column",
            ],
        )
        self.assertIn(blocks[1].image_key, parsed.images)
        self.assertEqual([b.block_index for b in blocks], list(range(len(blocks))))
