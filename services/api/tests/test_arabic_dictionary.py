"""Run the reader integration against an explicit local beta artifact."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from babeling_nlp import arabic_lookup, define


class ArabicLookup(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(
            list(arabic_lookup.keys("الْكِتَابُ")), ["الْكِتَابُ", "الكتاب", "كتاب"]
        )
        self.assertIn("كتاب", list(arabic_lookup.stems("كتابها")))
        self.assertIn("أخت", list(arabic_lookup.stems("لأخته")))
        self.assertEqual(list(arabic_lookup.stems("New York")), [])

    @unittest.skipUnless(os.getenv("ARABIC_TEST_DB"), "requires local Arabic build")
    def test_live_passages(self):
        from api import config
        from api.routes.arabic_demo import sample_cards

        with (
            patch.object(define, "DB_PATH", Path(os.environ["ARABIC_TEST_DB"])),
            patch.object(config, "ARABIC_BETA", True),
        ):
            results = sample_cards("market")["ar"]["words"]
            self.assertIn("to go", results[0]["meanings"][0]["gloss"])
            self.assertEqual(results[13]["meanings"][0]["gloss"], "gold")
            train = sample_cards("sample")["ar"]["words"]
            self.assertEqual(train[9]["meanings"][0]["gloss"], "book")
            garden = sample_cards("garden")
            self.assertTrue(
                any(
                    entry and entry["meanings"][0]["gloss"] == "كِتَاب"
                    for entry in garden["en"]["words"].values()
                )
            )
