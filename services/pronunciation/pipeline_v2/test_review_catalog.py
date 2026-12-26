import unittest

from .policies import unit
from .reconcile_catalog import split
from .review_catalog import digest, identity, japanese_repair, review


class Review(unittest.TestCase):
    def setUp(self):
        self.t = "A. Silva"
        self.p = unit(0, len(self.t), self.t, "check_internal_boundary")
        self.row = {
            "location": "b",
            "text": self.t,
            "source": "original",
            "neighbors": {},
            "holds": [],
            "narration": [self.p],
        }
        self.key = digest(identity("pt", self.row) + [self.p["span"]])

    def test_keep_initial(self):
        self.assertIsNone(split("pt", self.row, self.p, "S"))
        self.assertEqual(
            review("pt", self.row, None, {"internal": {self.key: "K"}}, {}),
            ["context_boundary"],
        )
        self.assertFalse(self.row["narration"][0]["holds"])

    def test_unknown_or_extra(self):
        for label in ("KK", "U", ""):
            self.assertFalse(
                review("pt", self.row, None, {"internal": {self.key: label}}, {})
            )

    def test_changed_source(self):
        self.row["source"] = "edited"
        self.assertFalse(
            review("pt", self.row, None, {"internal": {self.key: "K"}}, {})
        )

    def test_both_neighbors(self):
        self.row["neighbors"] = {k: ["possible_continuation"] for k in "ac"}
        self.p["holds"] = ["check_neighbor"]
        links = {("b", "a"): "P", ("b", "c"): "J"}
        self.assertFalse(review("pt", self.row, None, {}, links))
        links["b", "c"] = "P"
        self.assertEqual(review("pt", self.row, None, {}, links), ["natural_pause"])

    def test_stale_japanese(self):
        self.assertIsNone(
            japanese_repair(self.row, {"ja": self.t, "source": "different"}, "あ")
        )
