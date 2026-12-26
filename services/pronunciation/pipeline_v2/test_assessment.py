import json
import tempfile
import unittest
from pathlib import Path

from .assessment import assess, damaged, edge_votes
from .review_catalog import digest, identity


class Assessment(unittest.TestCase):
    def setUp(self):
        self.row = {
            "location": "story:1:0:1",
            "text": "単語。",
            "source": "Word.",
            "target_sha": "test",
            "holds": [],
            "neighbors": {},
            "narration": [],
        }

    def test_real_braces(self):
        r = self.row | {"text": "原文。」}", "source": "Original.}"}
        self.assertIsNone(damaged("ja", r))
        self.assertIsNone(
            damaged("ja", r | {"source": "Original.", "text": "{原文。」}"})
        )

    def test_garbage(self):
        r = self.row | {"text": "原文。」} junk"}
        self.assertEqual(damaged("ja", r), "原文。」")
        self.assertEqual(assess("ja", r, None, {}, {}), ["quarantine_suffix"])
        self.assertEqual(r["holds"], ["source_corruption"])
        self.assertEqual(r["text"], "原文。」} junk")

    def test_punctuation_only(self):
        r = self.row | {"text": "原文。」}"}
        self.assertEqual(assess("ja", r, None, {}, {}), ["editorial_brace"])
        self.assertFalse(r["holds"])

    def test_votes_bind_context(self):
        a, b = "story:1:0:1", "story:1:0:2"
        left = self.row | {"neighbors": {b: ["possible_continuation"]}}
        right = self.row | {"location": b, "neighbors": {a: ["possible_continuation"]}}
        prev = self.row | {"location": "story:1:0:0", "text": "before"}
        key = ["ja", a, b, left["text"], right["text"], left["source"], right["source"]]
        decisions = {
            "retry": {"edge": {digest(key): "P"}},
            "assessment": {
                "edge": {digest(key + ["before", ""]): "P"},
                "scope": {
                    "ja|" + a: digest(identity("ja", left) + ["before", right["text"]])
                },
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "rows"

            def check():
                p.write_text("".join(json.dumps(r) + "\n" for r in (prev, left, right)))
                return edge_votes("ja", p, decisions)

            self.assertEqual(check()[a, b], "P")
            self.assertIn((a, None), check())
            decisions["retry"]["edge"][digest(key)] = "J"
            self.assertNotIn((a, b), check())
            decisions["retry"]["edge"][digest(key)] = "P"
            prev["text"] = "edited"
            self.assertFalse(check())
