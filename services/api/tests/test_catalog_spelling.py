import copy
import gzip
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from api.services.catalog_bucket import reverse
from api.services.catalog_spelling import project, reading_alignment


class ModernSpellingTest(unittest.TestCase):
    def setUp(self):
        self.pane = {
            "words": ["Try", "to", "-", "day", "again"],
            "spaces": [" ", "", "", " ", ""],
            "sentIds": [0, 0, 0, 0, 1],
            "parIds": [0] * 5,
            "sentToWordIds": {"0": [0, 1, 2, 3], "1": [4]},
            "parToWordIds": {"0": list(range(5))},
        }
        self.data = {
            "src": self.pane,
            "tgt": {"words": ["A", "B", "C"]},
            "align": {
                "srcToTgt": {"1": [0], "3": [0, 1], "4": [2]},
                "tgtToSrc": {"0": [1, 3], "1": [3], "2": [4]},
            },
        }
        self.edits = [[1, 4, "to-day", "today", 0, 0]]

    def test_compound_and_following_word_both_directions(self):
        raw = copy.deepcopy(self.data)
        result = project(self.data, "src", self.edits)
        self.assertEqual(raw, self.data)
        self.assertEqual(
            reverse(result), project(reverse(self.data), "tgt", self.edits)
        )
        view = result["src"]
        self.assertEqual(view["words"], ["Try", "today", "again"])
        self.assertEqual(view["spaces"], [" ", " ", ""])
        self.assertEqual(view["sourceWordIds"], [0, 1, 4])
        self.assertEqual(view["originalWords"], {"1": "to-day"})
        self.assertEqual(view["sentToWordIds"], {"0": [0, 1], "1": [2]})
        self.assertEqual(view["parToWordIds"], {"0": [0, 1, 2]})
        self.assertEqual(result["align"]["srcToTgt"], {"1": [0, 1], "2": [2]})
        self.assertEqual(result["align"]["tgtToSrc"], {"0": [1], "1": [1], "2": [2]})

    def test_single_and_stale(self):
        self.pane["words"][0] = "sè"
        single = [[0, 1, "sè", "sé", 0, 0]]
        view = project(self.data, "src", single)
        self.assertEqual(view["src"]["words"][0], "sé")
        self.assertEqual(self.pane["words"][0], "sè")
        self.assertIs(view["align"], self.data["align"])
        self.assertIs(project(self.data, "src", single * 2), self.data)
        for field, value in [
            ("spaces", " "),
            ("parIds", 1),
            ("sentIds", 1),
            ("words", "x"),
        ]:
            with self.subTest(field=field):
                stale = copy.deepcopy(self.data)
                stale["src"][field][2] = value
                self.assertIs(project(stale, "src", single + self.edits), stale)

    @patch.dict("os.environ", {"CATALOG_BUCKET_RELEASES": "{}"})
    def test_unpinned_edition(self):
        db = Mock()
        db.get_bind.return_value.dialect.name = "postgresql"
        db.execute.return_value.first.return_value = Mock(
            book_id="book", release_sha="other"
        )
        self.assertIs(reading_alignment(db, 3, "en", "fr", self.data), self.data)

    def test_manifest(self):
        path = (
            Path(__file__).parents[1]
            / "scripts/modern_spelling/core-candidate.jsonl.gz"
        )
        with gzip.open(path, "rt") as f:
            rows = list(map(json.loads, f))
        self.assertEqual(len({row["page_id"] for row in rows}), 6415)
        self.assertEqual(sum(len(row["edits"]) for row in rows), 23357)
        for row in rows:
            self.assertNotIn(row["book"], ("bambi", "carmen"))
            last = 0
            for start, end, old, new, _, _ in row["edits"]:
                self.assertTrue(last <= start < end)
                self.assertNotEqual(old, new)
                self.assertNotIn(old.lower(), ("thou", "thee", "thy", "hath"))
                last = end
