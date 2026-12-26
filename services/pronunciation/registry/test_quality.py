import re
import unittest
from unittest.mock import patch

import quality


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.item = {
            "state": "process",
            "take": ["original", 1, "sha"],
            "tokens": [0, 2],
        }
        self.c = {
            "master": "sha",
            "sha": "media",
            "starts": [0, 20],
            "tokens": [[0, 1], [1, 2]],
            "samples": 50,
            "bounds": None,
            "timeline": "mfa345",
        }
        self.result = {"clips": [self.c]}
        self.check = patch.object(quality, "media", return_value=None)
        self.check.start()
        self.addCleanup(self.check.stop)

    def test_hybrid_cut(self):
        self.item["state"] = "listen"
        self.c.update(timeline=quality.HYBRID, aligner="whisper-base", coarse=True,
                      starts=[0], tokens=[[0, 2]], bounds=[0, 50], clock="a"*64,
                      checked_edges=[{"sample":0, "end_of_master":True}, {"sample":50, "quiet_ms":80}])
        self.assertEqual(quality.assess(self.item, self.result, "sentence")[0], "verified")
        self.c["tokens"] = [[0, 1]]
        self.assertEqual(quality.assess(self.item, self.result, "sentence")[1], "invalid_coarse_cue")
        self.c["tokens"] = [[0, 2]]
        self.c["checked_edges"][1]["quiet_ms"] = 20
        self.assertEqual(quality.assess(self.item, self.result, "sentence")[1], "invalid_edges")

    def test_close_onsets(self):
        self.assertEqual(
            quality.assess(self.item, self.result, "sentence")[0], "verified"
        )
        self.c["starts"] = [0, 0]
        self.assertEqual(
            quality.assess(self.item, self.result, "sentence")[0], "failed"
        )

    def test_drift(self):
        self.c["master"] = "different"
        self.assertEqual(
            quality.assess(self.item, self.result, "sentence")[1], "wrong_master"
        )

    def test_dispute(self):
        self.assertEqual(
            quality.assess(
                {"state": "neighbor_review"}, {"hold": "neighbor_review"}, "sentence"
            )[0],
            "uncertain",
        )

    def test_pair(self):
        self.item["state"] = "needs_isolation"
        self.c["bounds"] = [0, 50]
        other = {**self.item, "tokens": [2, 4]}
        right = {**self.c, "bounds": [50, 100], "tokens": [[2, 3], [3, 4]]}
        r = {
            "words": [],
            "sentences": [self.item, other],
            "paragraph": {"tokens": [0, 4], "state": "blocked"},
        }
        results = [self.result, {"clips": [right]}, {"hold": "blocked"}]
        self.assertEqual(
            [d[2] for d in quality.classify(r, results)["sentence"]], ["verified"] * 2
        )
        right["bounds"][0] = 49
        self.assertEqual(
            [d[2] for d in quality.classify(r, results)["sentence"]], ["uncertain"] * 2
        )


class WatchTests(unittest.TestCase):
    @patch.object(quality.time, "strftime", lambda fmt: "2026-12-22 12:00:00")
    @patch.object(quality, "ROOT")
    @patch.object(quality, "query")
    def test_watch_layouts_and_report(self, query, root):
        root.__truediv__.return_value.exists.return_value = False
        root.__truediv__.return_value.read_bytes.side_effect = FileNotFoundError
        rows = [("word", "verified", "", 1000), ("sentence", "failed", "", 1)]
        query.side_effect = lambda sql: rows if "summary" in sql else [("abcdef00", 4)]
        total = dict(word=7000000, sentence=1, paragraph=0)
        plain, _, remaining = quality.status("batch", total)
        self.assertEqual(remaining, 6999000)
        self.assertIn("MFA only abcdef00", plain)
        self.assertNotIn("\033", plain)
        for width in (52, 55, 80, 120):
            text, _, pending = quality.status("batch", total, columns=width)
            self.assertEqual(pending, remaining)
            self.assertIn("6,999,000", text)
            self.assertIn("1,001 / 7,000,001", text)
            self.assertEqual({len(line) for line in text.splitlines()}, {min(width-1, 96)})
            colored, _, _ = quality.status("batch", total, columns=width, color=True)
            self.assertIn("\033[31m", colored)
            self.assertEqual(re.sub(r"\033\[[0-9;]+m", "", colored), text)
        total["word"] = 1000
        text, _, pending = quality.status("batch", total, columns=80)
        self.assertEqual(pending, 0)
        self.assertIn("COMPLETE", text)
        self.assertIn("100.00%", text)
