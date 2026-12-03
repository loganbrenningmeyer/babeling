import unittest
from unittest.mock import patch

import pymupdf
from api.parsing.pdf import PdfParser


class PdfFigureTests(unittest.TestCase):
    def panel_document(self, rotation=0):
        with pymupdf.open() as panel, pymupdf.open() as doc:
            diagram = panel.new_page(width=110, height=100)
            for i, label in enumerate(("Input", "Filter", "Output")):
                y = 5 + 30 * i
                diagram.draw_rect((15, y, 95, y + 16), fill=(0.7, 0.8, 0.9))
                diagram.insert_text((20, y + 12), label)
                if i:
                    diagram.draw_line((50, y - 14), (50, y))
            page = doc.new_page(width=300, height=340)
            page.insert_text((20, 36), "Prose before the figure.")
            for x in (25, 165):
                page.show_pdf_page(pymupdf.Rect(x, 55, x + 110, 155), panel, 0)
            page.insert_text((20, 175), "Figure 1. Two panels.")
            page.set_rotation(rotation)
            return doc.tobytes()

    def test_renders_panels_once_and_keeps_caption_in_reading_order(self):
        for rotation in (0, 90):
            with self.subTest(rotation=rotation):
                parsed = PdfParser().build_document(
                    pdf_bytes=self.panel_document(rotation)
                )
                blocks = parsed.pages[0].blocks
                self.assertEqual(
                    [b.text for b in blocks],
                    ["Prose before the figure.", None, "Figure 1. Two panels."],
                )
                image = parsed.images[blocks[1].image_key]
                self.assertEqual(image.media_type, "image/png")
                pix = pymupdf.Pixmap(image.data)
                self.assertFalse(pix.is_unicolor)
                self.assertEqual(pix.width > pix.height, rotation == 0)

    def test_failed_render_preserves_labels(self):
        data = self.panel_document()
        with patch.object(
            pymupdf.Page, "get_pixmap", side_effect=ValueError("render failed")
        ), self.assertLogs("api.parsing.pdf.figures"):
            parsed = PdfParser().build_document(pdf_bytes=data)
        self.assertIn("Input", parsed.get_full_text())
        self.assertIn("Figure 1.", parsed.get_full_text())
        self.assertFalse(parsed.images)

    def test_text_and_page_rules_remain_text(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            for i in range(6):
                y = 30 + i * 20
                page.insert_text((20, y), f"Section {i}")
                page.draw_line((20, y + 3), (270, y + 3))
            parsed = PdfParser().build_document(pdf_bytes=doc.tobytes())
        self.assertFalse(parsed.images)
        self.assertIn("Section 5", parsed.get_full_text())
