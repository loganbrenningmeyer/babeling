import csv
import io
import unittest

import arabic

from .evaluate import Comparison
from .plan import prepare
from .policies import qwen, unit, vocalized
from .refine import japanese_parts, refine
from .test_stage1 import row


def example(lang, text, reading=None):
    source = row(lang, text)

    def adapt(r):
        if lang == "ar":
            return vocalized(r, {arabic.key(r): reading}, {})
        return qwen(lang, r, {}, {})

    return prepare(lang, source, adapt, {})


class ComparisonTests(unittest.TestCase):
    def test_title(self):
        r = example("pt", "O Sr. Hyde voltou.")
        self.assertEqual(refine("pt", r), "title")
        self.assertEqual(r["status"], "candidate")
        for t in ["O Sr. Hyde voltou. Depois saiu.", "Foi a St. Olaf.", "K. K. K.!"]:
            r = example("pt", t)
            refine("pt", r)
            self.assertEqual(r["status"], "held")

    def test_hold_survives(self):
        r = example("pt", "O Sr. Hyde " + "voltou " * 45)
        refine("pt", r)
        self.assertEqual(r["narration"][0]["holds"], ["long_prompt"])

    def test_arabic_projection(self):
        r = example("ar", "ذهب الولد. عاد الولد.", "ذَهَبَ الْوَلَدُ. عَادَ الْوَلَدُ.")
        c = Comparison(csv.writer(io.StringIO()))
        c.apply("ar", r)
        self.assertEqual(c.totals["single_to_multipart"], 1)
        for p in r["narration"]:
            self.assertEqual(p["spoken"], r["evidence"][slice(*p["reading_span"])])
        r = example("ar", "ذهب... وعاد.", "ذَهَبَ... وَعَادَ.")
        self.assertEqual(refine("ar", r), "ellipsis")
        self.assertEqual(len(r["narration"]), 1)

    def test_ja_projection(self):
        p = unit(0, 4, "猫。犬。", target="ねこいぬ", alternate="猫。犬。")
        words = [unit(0, 1, "ネコ"), unit(2, 3, "イヌ")]

        def project():
            return japanese_parts(
                "猫。犬。", p, words, {"猫。": "ねこ", "犬。": "いぬ"}.get
            )

        self.assertEqual(len(project()), 2)
        p["target"] = "ねこけん"
        self.assertIsNone(project())

    def test_quote_and_word_crossing(self):
        r = example("ko", "“왔어요. 갔어요.”")
        self.assertEqual(refine("ko", r), "unresolved")
        r = example("ko", "왔어요. 갔어요.")
        r["words"][0]["span"][1] = 6
        self.assertEqual(refine("ko", r), "unresolved")

    def test_overlength_is_not_ready(self):
        r = example("ko", "사람이 " * 90 + "왔다.")
        c = Comparison(csv.writer(io.StringIO()))
        c.apply("ko", r)
        self.assertEqual(c.totals["consolidated_held"], 1)
