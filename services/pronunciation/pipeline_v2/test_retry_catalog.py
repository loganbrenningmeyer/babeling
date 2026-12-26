import unittest

from .policies import unit
from .retry_catalog import evidence, retry, retry_japanese
from .review_catalog import digest, identity


class TestRetries(unittest.TestCase):
    def test_counter(self):
        words = [[0, 1, "一", "いち"], [1, 2, "歩", "ほ"]]
        self.assertTrue(evidence("一歩", 0, 2, "いっぽ", words))
        self.assertFalse(evidence("一歩", 0, 1, "いっ", words))
        self.assertFalse(evidence("一歩", 0, 2, "いっぽう", words))

    def test_initial(self):
        self.assertTrue(evidence("Ｂ氏", 0, 1, "びー", []))
        self.assertFalse(evidence("Best", 0, 1, "びー", []))

    def test_missing_answer(self):
        row = {"text": "何一歩", "source": "example"}
        draft = {
            "ja": row["text"],
            "source": "example",
            "holds": [[0, "何"], [1, "一"]],
            "words": [[0, 1, "何", "なん"]],
        }
        self.assertIsNone(retry_japanese(row, draft, [[0, 1, "なん"]]))

    def test_retry_split(self):
        t = "Fim. Começo."
        row = {
            "location": "a",
            "text": t,
            "source": "src",
            "holds": [],
            "words": [unit(0, 3, "Fim"), unit(5, 11, "Começo")],
            "narration": [unit(0, len(t), t, "check_internal_boundary")],
            "neighbors": {},
        }
        key = digest(identity("pt", row) + [[0, len(t)]])
        decisions = {"internal": {key: "SS"}, "retry": {"internal": {key: "S"}}}
        self.assertEqual(retry("pt", row, None, decisions, {}), ["context_boundary"])
        self.assertEqual([p["span"] for p in row["narration"]], [[0, 4], [5, 12]])

    def test_unchanged(self):
        row = {"holds": [], "narration": [unit(0, 1, "a")]}
        self.assertEqual(retry("pt", row, None, {"retry": {}}, {}), [])

    def test_indexed_exclamation(self):
        from .reconcile_catalog import split

        for t, allowed in (("Sim!... Fim.", True), ("Sim.... Fim.", False)):
            p = unit(0, len(t), t, "check_internal_boundary")
            row = {"text": t, "words": [unit(0, 3, "Sim"), unit(8, 11, "Fim")]}
            self.assertIsNone(split("pt", row, p, "S"))
            self.assertEqual(bool(split("pt", row, p, "S", indexed=True)), allowed)

    def test_vowel_length(self):
        self.assertTrue(
            evidence(
                "一週間",
                0,
                3,
                "いっしゅうかん",
                [[0, 1, "一", "いち"], [1, 3, "週間", "しゅうかん"]],
            )
        )
        self.assertTrue(evidence("XI.", 0, 2, "じゅういち", []))
        self.assertFalse(evidence("XI.", 0, 2, "じゅうに", []))
