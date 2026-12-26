import unittest
from copy import deepcopy

from .boundaries import resolve_pairs
from .policies import unit
from .review_catalog import digest, identity


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.rows = {}
        a, b = "story:1:0:1", "story:1:0:2"
        for loc, other, text in [(a, b, "DR."), (b, a, "JEKYLL")]:
            self.rows[loc] = {
                "text": text,
                "source": text,
                "location": loc,
                "neighbors": {other: ["possible_abbreviation"]},
                "status": "held",
                "holds": [],
                "words": [unit(0, len(text.rstrip(".")), text.rstrip("."))],
                "narration": [unit(0, len(text), text, "check_neighbor")],
            }
        self.rule = {
            "locations": [a, b],
            "bind": digest([identity("pt", r) for r in self.rows.values()]),
            "action": "title",
        }

    def test_title(self):
        before = deepcopy(self.rows)
        rows, groups = resolve_pairs("pt", self.rows, [self.rule])
        self.assertEqual(before, self.rows)
        self.assertEqual(groups[0]["pieces"][0]["spoken"], "Doutor JEKYLL")
        self.assertEqual(
            [x["group_span"] for x in groups[0]["members"]], [[0, 3], [4, 10]]
        )
        self.assertEqual(
            {r["narration"][0]["group_id"] for r in rows.values()}, {groups[0]["id"]}
        )

    def test_separate(self):
        self.rule["action"] = "paragraph"
        _, groups = resolve_pairs("pt", self.rows, [self.rule])
        self.assertEqual(len(groups), 2)

    def test_changed_source(self):
        next(iter(self.rows.values()))["source"] = "edited"
        with self.assertRaises(ValueError):
            resolve_pairs("pt", self.rows, [self.rule])

    def test_overlapping(self):
        with self.assertRaises(ValueError):
            resolve_pairs("pt", self.rows, [self.rule, self.rule])

    def test_preserve_other_holds(self):
        next(iter(self.rows.values()))["narration"][0]["holds"].append("reading_review")
        with self.assertRaises(ValueError):
            resolve_pairs("pt", self.rows, [self.rule])

    def test_crossing_word(self):
        second = list(self.rows.values())[1]
        second["text"] = "A. B"
        second["narration"] = [unit(0, 4, "A. B", "check_neighbor")]
        second["words"] = [unit(0, 4, "A B")]
        self.rule.update(
            right_ends=[2], bind=digest([identity("pt", r) for r in self.rows.values()])
        )
        with self.assertRaises(ValueError):
            resolve_pairs("pt", self.rows, [self.rule])
