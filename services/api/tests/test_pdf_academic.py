"""Small, generated fixtures for failure modes in academic PDFs."""

import unittest

import pymupdf

from api.parsing.pdf import PdfParser
from api.parsing.pdf.math_layout import preserve_math
from api.parsing.pdf.paragraphs import paragraph_blocks
from api.parsing.pdf.preview import _display_formula_boxes, page_geometry


def span(text, font, box, baseline):
    return dict(text=text, font=font, size=10, bbox=box, origin=(box[0], baseline), flags=0)


def line(*spans):
    rect = pymupdf.Rect(spans[0]["bbox"])
    for s in spans[1:]:
        rect |= pymupdf.Rect(s["bbox"])
    return dict(spans=spans, bbox=tuple(rect), dir=(1, 0))


class AcademicPdfTests(unittest.TestCase):
    def test_columns_restart_after_spanning_heading(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=500, height=540)
            for start in (80, 320):
                for i in range(3):
                    for x, label in [(30, "Left"), (262, "Right")]:
                        page.insert_text((x, start + 42*i), f"{label} paragraph {i} has enough text to span the column.", fontsize=8)
            page.insert_text((130, 245), "A heading shared by both columns", fontsize=15)
            data = doc.tobytes()

        for positioned in (False, True):
            parsed = PdfParser().build_document(pdf_bytes=data, reader_layout=positioned)
            order = [b.text.split()[0] for b in parsed.pages[0].blocks]
            pair = ["Left"] * 3 + ["Right"] * 3
            self.assertEqual(order, pair + ["A"] + pair)

    def test_justified_word_groups_share_one_line(self):
        parts = ["path-interception ", "axioms for directed graphs ", "hold ", "here"]
        lines = [line(span(text, "Times", (x, 10, end, 20), 18))
                 for text, x, end in zip(parts, [10, 108, 239, 272], [90, 233, 267, 290])]
        lines.append(line(span("on the next line.", "Times", (10, 22, 110, 32), 30)))
        paragraph, = paragraph_blocks([{"lines": lines}], 0)
        self.assertEqual(paragraph.text, "".join(parts) + " on the next line.")

    def test_detached_integral_stays_with_following_row(self):
        upper = line(span("First expression ", "Times", (10, 10, 65, 20), 18),
                     span("x", "CMSY10", (65, 10, 140, 28), 18))
        lower = line(span("Next expression ", "Times", (10, 22, 62, 32), 30),
                     span("q", "CMMI10", (62, 22, 69, 32), 30))
        integral = line(span("∫", "CMEX10", (72, 21, 78, 31), 21))
        right = line(span("dx", "CMMI10", (80, 22, 90, 32), 30),
                     span(" ends here", "Times", (90, 22, 145, 32), 30))
        blocks = [dict(lines=[row], bbox=row["bbox"], number=n)
                  for n, row in [(0, upper), (2, integral), (1, lower), (3, right)]]
        formulas = {}
        list(preserve_math(blocks, formulas, pymupdf.Matrix(1, 1)))
        self.assertEqual([v["alt"] for v in formulas.values()], ["x", "q∫dx"])

    def test_tx_equation_and_limits_stay_as_artwork(self):
        row = line(span("C", "LibertineMathMI", (30, 20, 40, 30), 28),
                   span("=", "txmiaX", (40, 20, 50, 30), 28),
                   span("∑", "txexs", (50, 20, 60, 30), 28),
                   span("c", "Libertine", (60, 20, 70, 30), 28))
        art, = preserve_math([{"lines": [row]}], {}, pymupdf.Matrix(1, 1))
        self.assertTrue(art["formula"])
        boxes = _display_formula_boxes([art, {"bbox": (51, 32, 60, 40)}, {"bbox": (120, 32, 130, 40)}])
        self.assertEqual(len(boxes), 2)
        self.assertIn(pymupdf.Rect(30, 20, 70, 40), boxes)

    def test_scanned_strips_with_ocr_reflow_but_visible_text_can_overlay(self):
        from api.parsing.pdf.preview import render_geometry

        for hidden in (False, True):
            with self.subTest(hidden=hidden), pymupdf.open() as doc:
                page = doc.new_page(width=200, height=300)
                tile = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 150), False)
                tile.clear_with(245)
                for y in (0, 150):
                    page.insert_image((0, y, 200, y+150), pixmap=tile)
                page.insert_text((20, 90), "A readable line", render_mode=3 if hidden else 0)
                geometry = page_geometry(doc, 1)
                layout = render_geometry(doc, geometry)
                self.assertEqual(layout["background"] is None, hidden)
                if hidden:
                    passage, scan = layout["regions"]
                    self.assertEqual(passage["text"], "A readable line")
                    self.assertEqual(scan, {"kind": "image", "box": list(page.rect)})
                    self.assertEqual(len(geometry["regions"]), 3)
