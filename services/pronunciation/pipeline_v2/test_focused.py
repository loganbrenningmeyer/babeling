import copy
import unittest

from .focused import apply, reviewed_pause
from .policies import unit
from .review_catalog import digest, identity


class Focused(unittest.TestCase):
    def setUp(self):
        self.t = "Sim... Vamos."
        self.r = {
            "location": "book:1:0:2",
            "source": "Yes... Let's go.",
            "text": self.t,
            "words": [unit(0, 3, "Sim"), unit(7, 12, "Vamos")],
            "narration": [unit(0, len(self.t), self.t, "check_internal_boundary")],
            "holds": [],
        }
        self.rule = {
            "mode": "ellipsis",
            "cut": "...",
            "bind": digest(identity("pt", self.r)),
        }
        self.rules = {"pt|book:1:0:2": self.rule}

    def test_correct_offsets(self):
        self.assertEqual(apply("pt", self.r, self.rules, {}), ["focused_ellipsis"])
        self.assertEqual([x["span"] for x in self.r["narration"]], [[0, 6], [7, 13]])
        self.assertEqual(
            [x["spoken"] for x in self.r["narration"]], ["Sim...", "Vamos."]
        )

    def test_stale_source_and_target(self):
        for field in ("source", "text"):
            row = self.r | {field: "other"}
            self.assertEqual(apply("pt", row, self.rules, {}), [])
            self.assertEqual(row["narration"], self.r["narration"])

    def test_no_crossing_word(self):
        self.r["words"].append(unit(5, 9, "x"))
        old = copy.deepcopy(self.r)
        self.assertEqual(apply("pt", self.r, self.rules, {}), ["focused_unresolved"])
        self.assertEqual(self.r, old)

    def test_preserve_other_hold(self):
        self.r["narration"][0]["holds"].append("check_neighbor")
        self.assertFalse(reviewed_pause("pt", self.r, "..."))

    def test_mismatched_prompt(self):
        self.r["narration"][0]["spoken"] = "Sim. Vamos."
        self.assertFalse(reviewed_pause("pt", self.r, "..."))

    def test_silence_requires_marker(self):
        self.rule["mode"] = "silent"
        self.assertEqual(apply("pt", self.r, self.rules, {}), ["focused_unresolved"])
        self.assertEqual(self.r["holds"], [])
