import unittest

import pymupdf

from api.parsing.pdf.math_layout import preserve_math


class InlineMathTests(unittest.TestCase):
    def test_tall_symbol_stays_in_column_and_excludes_next_printed_line(self):
        def span(text, font, box, baseline):
            return dict(text=text, font=font, bbox=box, size=10, origin=(box[0], baseline))

        prose = span("An input ", "Times", (110, 30, 144, 40), 38)
        symbol = span("∈", "CMSY10", (144, 29, 154, 48), 38)
        math_line = dict(bbox=(110, 29, 154, 48), spans=[prose, symbol])
        other = span("Neighbor column", "Times", (20, 30, 90, 40), 38)
        following = span("next line", "Times", (110, 42, 160, 52), 50)
        lines = [math_line] + [dict(bbox=s["bbox"], spans=[s]) for s in (other, following)]
        formulas = {}
        blocks = list(preserve_math([{"lines": [line]} for line in lines], formulas, pymupdf.Matrix(1, 1)))
        self.assertEqual(len(blocks), 3)
        self.assertEqual(blocks[0]["lines"][0]["bbox"][0], 110)
        self.assertEqual(formulas["BBLMATH1X"]["box"][3], 42)

    def test_upright_subscript_stays_in_the_math_crop(self):
        spans = [
            dict(text="Use ", font="Times", bbox=(20, 25, 40, 35), origin=(20, 33), size=10),
            dict(text="c", font="CMMI10", bbox=(40, 25, 45, 35), origin=(40, 33), size=10),
            dict(text="text", font="CMR7", bbox=(45, 29, 58, 36), origin=(45, 34.5), size=7),
            dict(text=" here.", font="Times", bbox=(58, 25, 84, 35), origin=(58, 33), size=10),
        ]
        line = dict(bbox=(20, 25, 84, 36), spans=spans)
        formulas = {}
        blocks = list(preserve_math([{"lines": [line]}], formulas, pymupdf.Matrix(1, 1)))
        self.assertEqual(formulas["BBLMATH1X"]["alt"], "ctext")
        self.assertEqual(formulas["BBLMATH1X"]["box"][2], 58)
        self.assertEqual(blocks[0]["lines"][0]["spans"][0]["text"].split(), ["Use", "BBLMATH1X", "here."])

    def test_roman_base_and_bold_script_start_a_split_formula(self):
        def span(text, font, x, right, y, size):
            return dict(text=text, font=font, bbox=(x, y-size, right, y+2), origin=(x, y), size=size)

        first = dict(bbox=(10, 18, 64, 32), spans=[
            span("tokens ", "Times", 10, 55, 30, 10),
            span("t", "CMR10", 55, 60, 30, 10),
            span("g", "CMBX7", 60, 64, 25, 7),
        ])
        rest = dict(bbox=(60, 20, 110, 35), spans=[
            span("i", "CMMI7", 60, 64, 33, 7),
            span(" are used", "Times", 64, 110, 30, 10),
        ])
        formulas = {}
        blocks = list(preserve_math([{"lines": [first]}, {"lines": [rest]}], formulas, pymupdf.Matrix(1, 1)))
        self.assertEqual(len(blocks), 1)
        self.assertEqual(formulas["BBLMATH1X"]["alt"], "tgi")
        self.assertEqual(blocks[0]["lines"][0]["spans"][0]["text"].split(),
                         ["tokens", "BBLMATH1X", "are", "used"])
