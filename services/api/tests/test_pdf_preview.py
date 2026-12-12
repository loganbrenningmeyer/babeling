import base64
import unittest

import pymupdf

from api.parsing.pdf.preview import preview_page


def pixels(snapshot):
    return pymupdf.Pixmap(base64.b64decode(snapshot.split(",", 1)[1])).samples


class PdfPreviewTests(unittest.TestCase):
    def test_text_replacement_preserves_underlying_art(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=240, height=120)
            page.draw_rect((10, 10, 230, 100), fill=(0.3, 0.5, 0.7))
            artwork = page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).samples
            page.insert_text((15, 40), "Heading", fontname="tibo", fontsize=18)
            preview = preview_page(doc, 1)
            region, = preview["regions"]
            self.assertEqual(region["text"], "Heading")
            self.assertTrue(region["bold"] and region["serif"])
            self.assertEqual(region["size"], 18)
            self.assertEqual(pixels(preview["background"]), artwork)
            self.assertNotEqual(pixels(preview["original"]), artwork)

    def test_ruled_table_stays_as_artwork_and_caption_stays_as_text(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=240, height=140)
            for x in (20, 110, 220):
                page.draw_line((x, 20), (x, 80))
            for y in (20, 40, 60, 80):
                page.draw_line((20, y), (220, y))
            for y, name, value in ((34, "Method", "Time"), (54, "First", "0.017"), (74, "Second", "1.050")):
                page.insert_text((25, y), name, fontsize=9)
                page.insert_text((115, y), value, fontsize=9)
            table_clip = pymupdf.Rect(19, 19, 221, 81)
            original = page.get_pixmap(clip=table_clip).samples
            page.insert_text((20, 100), "Table 1. Speed comparison.", fontsize=9)

            preview = preview_page(doc, 1)

            self.assertEqual([r["kind"] for r in preview["regions"]], ["table", "text"])
            self.assertEqual(preview["regions"][1]["text"], "Table 1. Speed comparison.")
            self.assertEqual(page.get_pixmap(clip=table_clip).samples, original)
            self.assertNotIn("Speed comparison", page.get_text())

    def test_content_fit_includes_untracked_art_near_page_edge(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=240, height=180)
            self.assertIsNone(preview_page(doc, 1)["contentBox"])
            page.insert_text((60, 100), "Centered text.", fontsize=10)
            page.draw_line((220, 34), (230, 34), color=(0.8, 0.8, 0.8))

            preview = preview_page(doc, 1)

        region, = preview["regions"]
        self.assertEqual(region["kind"], "text")
        left, top, right, bottom = preview["contentBox"]
        self.assertGreater(left, 0)
        self.assertGreater(top, 0)
        self.assertLess(top, 34)
        self.assertEqual(right, 240)
        self.assertLess(bottom, 180)

    def test_ruled_title_uses_centered_fit_box_without_changing_text(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=400, height=500)
            page.draw_line((50, 30), (350, 30), width=4)
            page.draw_line((50, 110), (350, 110), width=1)
            for text, y in (("A short title", 65), ("A longer second line", 89)):
                width = pymupdf.get_text_length(text, fontname="tibo", fontsize=19)
                page.insert_text((200 - width / 2, y), text, fontname="tibo", fontsize=19)
            page.insert_text((60, 139), "Author", fontsize=12)
            preview = preview_page(doc, 1)

        first, second, author = preview["regions"]
        self.assertEqual(first["text"], "A short title")
        self.assertEqual(second["text"], "A longer second line")
        self.assertNotIn("titleBox", author)
        for region in (first, second):
            left, top, right, bottom = region["titleBox"]
            self.assertEqual((left + right) / 2, 200)
            self.assertGreater(top, 32)
            self.assertLess(bottom, 109.5)
        self.assertLessEqual(first["titleBox"][3], second["titleBox"][1])

    def test_rotation_keeps_original_and_reflowable_text(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=160, height=240)
            page.insert_text((30, 50), "Rotated")
            page.set_rotation(90)
            preview = preview_page(doc, 1)
            self.assertEqual((preview["width"], preview["height"]), (240, 160))
            self.assertEqual(preview["regions"][0]["text"], "Rotated")
            self.assertIsNone(preview["background"])

    def test_vertical_margin_stamp_keeps_horizontal_page_layout(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=200, height=240)
            blank = page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).samples
            page.insert_text((55, 60), "Paper title")
            page.insert_text((20, 180), "Vertical stamp", rotate=90)
            preview = preview_page(doc, 1)
            regions = {r["text"]: r for r in preview["regions"]}
            self.assertNotIn("frame", regions["Paper title"])
            x, y, width, height, angle = regions["Vertical stamp"]["frame"]
            self.assertEqual(angle, -90)
            self.assertGreater(width, height)
            self.assertAlmostEqual(y, 180, places=2)
            self.assertEqual(pixels(preview["background"]), blank)

    def test_math_is_preserved_in_display_and_inline_regions(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=240, height=140)
            page.insert_text((35, 40), "Let")
            page.insert_text((55, 40), "a", fontname="symb")
            page.insert_text((67, 40), "vary.")
            page.insert_text((60, 80), "a=b", fontname="symb")
            page.insert_text((160, 80), "(1)")
            preview = preview_page(doc, 1)
            text = " ".join(r["text"] for r in preview["regions"] if r["kind"] == "text")
            marker, = preview["formulas"]
            self.assertIn(marker, text)
            self.assertIn("vary.", text)
            self.assertNotIn("(1)", text)
            formula, = [r for r in preview["regions"] if r["kind"] == "formula"]
            self.assertGreater(formula["box"][2], 160)
            self.assertIn("(1)", page.get_text())

    def test_mixed_emphasis_stays_on_its_original_words(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            x = 40
            for text, font in [("Adapter ", "tibo"), ("methods ", "tiro"), ("vary.", "tiit")]:
                page.insert_text((x, 50), text, fontname=font, fontsize=12)
                x += pymupdf.get_text_length(text, fontname=font, fontsize=12)
            region, = preview_page(doc, 1)["regions"]
            self.assertFalse(region["bold"] or region["italic"])
            self.assertEqual("".join(run["text"] for run in region["runs"]), region["text"])
            self.assertEqual([(r["text"].strip(), r["bold"], r["italic"]) for r in region["runs"]],
                             [("Adapter", True, False), ("methods", False, False), ("vary.", False, True)])

    def test_saved_math_fragment_keeps_its_text_and_gets_a_separate_line(self):
        from api.parsing.pdf.preview import render_geometry

        with pymupdf.open() as doc:
            doc.new_page()
            rows = [
                dict(kind="text", text="tokens tg", box=[58, 559, 295, 643], size=10),
                dict(kind="text", text="BBLMATH1X allow", box=[91, 627, 295, 645], size=10),
                dict(kind="text", text="Other column", box=[317, 627, 553, 645], size=10),
            ]
            geometry = dict(page=1, regions=rows, redactions=[], width=612, height=792,
                            formulas={"BBLMATH1X": {"box": [91, 627, 160, 645]}})
            fitted = render_geometry(doc, geometry)["regions"]
            self.assertEqual([r["text"] for r in fitted], [r["text"] for r in rows])
            self.assertLessEqual(fitted[0]["box"][3], fitted[1]["box"][1])
            self.assertEqual(fitted[2], rows[2])
            self.assertEqual(rows[0]["box"][3], 643)
