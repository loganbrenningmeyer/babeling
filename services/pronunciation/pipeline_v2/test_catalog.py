import unittest

from .policies import unit
from .reconcile_catalog import agreement, cuts, eligible, number_words, reconcile, split


class Catalog(unittest.TestCase):
    def test_dialogue(self):
        t = "“안나! 안나!” 아버지가 불렀다."
        p = unit(0, len(t), t, "check_internal_boundary")
        row = {"text": t, "words": [unit(1, 3, "안나"), unit(5, 7, "안나")]}
        parts = split("ko", row, p)
        self.assertEqual(
            [x["spoken"] for x in parts], ["“안나!", "안나!” 아버지가 불렀다."]
        )
        self.assertEqual(
            [t[slice(*x["span"])] for x in parts], [x["spoken"] for x in parts]
        )
        p["holds"].append("check_neighbor")
        self.assertIsNone(split("ko", row, p))

    def test_keep_initials_and_titles(self):
        self.assertIsNone(cuts("pt", "J. Smith voltou."))
        self.assertEqual(cuts("pt", "St. Louis fica longe."), [])
        self.assertEqual(cuts("pt", "O Sr. Silva chegou. Depois saiu."), [19])

    def test_grouped_number(self):
        t = "عند 50,000 جنيه"
        r = {"text": t, "evidence": t, "words": []}
        self.assertTrue(number_words(r, {"word|50,000": "خمسون ألفاً"}))
        self.assertEqual(r["words"][1]["span"], [4, 10])
        self.assertEqual(r["words"][1]["spoken"], "خمسون ألفاً")

    def test_budgets(self):
        for l, n in [("pt", 618), ("ko", 274), ("ja", 224)]:
            p = unit(0, n, "a" * n, target="a", alternate="a")
            self.assertTrue(eligible(l, p))
            p["spoken"] += "a"
            self.assertFalse(eligible(l, p))

    def test_ja_reading(self):
        import ja_luna

        d = {
            "source": "one",
            "ja": "一",
            "holds": [[0, "一"]],
            "words": [[0, 1, "一", "いち"]],
        }
        k = ja_luna.key(d)
        d["luna"] = {"key": k, "conflicts": [], "full": "いち"}
        self.assertFalse(agreement(d, {k: "いち|ひと"}))
        self.assertTrue(agreement(d, {k: "いち|いち"}))
        d["source"] = "first"
        self.assertFalse(agreement(d, {k: "いち|いち"}))

    def test_holds_survive(self):
        p = unit(0, 4, "test", "reading_review")
        r = {
            "evidence": None,
            "location": "book:1:0:1",
            "text": "test",
            "holds": [],
            "narration": [p],
            "words": [],
        }
        reconcile("pt", r)
        self.assertEqual(p["holds"], ["reading_review"])

    def test_dotted_katakana_requires_evidence(self):
        from .reconcile_catalog import recover_names

        d = {
            "ja": "ホームズ・ワトソン",
            "full": "ほーむずわとそん",
            "holds": [[0, "ホームズ・ワトソン"]],
            "audio_words": [],
        }
        fixed = recover_names(d)
        self.assertEqual(fixed["holds"], [])
        self.assertEqual(fixed["audio_words"][0][3], d["full"])
        self.assertTrue(recover_names(d | {"full": "ほーむず"})["holds"])
        self.assertTrue(
            recover_names(d | {"audio_words": fixed["audio_words"]})["holds"]
        )

    def test_currency_word_ownership(self):
        from unittest.mock import patch

        from .reconcile_catalog import recover_amounts

        r = {
            "text": "2,500フラン",
            "words": [],
            "narration": [unit(0, 8, "2,500フラン", target="にせんごひゃくふらん")],
        }
        with patch("ja_stage.phonetic", return_value="にせんごひゃく"):
            self.assertEqual(recover_amounts(r), 1)
            self.assertEqual(r["words"][0]["span"], [0, 5])
            self.assertEqual(recover_amounts(r), 0)
