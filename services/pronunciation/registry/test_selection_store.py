import unittest

from selection_review import interval
from selection_store import validate


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.meta = ["pane", "build", "sha", 20, 22]
        self.refs = {("original", 1, "hash", "v")}
        self.mapping = {
            "pane_sha": "pane",
            "build": "build",
            "source_sha": "sha",
            "voice": "v",
            "words": [],
            "sentences": [
                {
                    "tokens": [20, 22],
                    "state": "process",
                    "take": ["original", 1, "hash"],
                }
            ],
            "paragraph": {"tokens": [20, 22], "state": "process", "sequence": [0]},
        }

    def test_sequence(self):
        self.assertEqual(
            validate(self.mapping, self.meta, self.refs)["sentence.process"], 1
        )
        self.mapping["sentences"][0]["state"] = "listen"
        with self.assertRaisesRegex(ValueError, "Unsafe sequence"):
            validate(self.mapping, self.meta, self.refs)

    def test_voice(self):
        self.mapping["voice"] = "other"
        with self.assertRaisesRegex(ValueError, "Unknown recording"):
            validate(self.mapping, self.meta, self.refs)

    def test_range(self):
        self.assertEqual(interval("bytes=0-0", 20), (0, 1))
        self.assertEqual(interval("bytes=10-", 20), (10, 20))
        self.assertEqual(interval("bytes=-3", 20), (17, 20))
        for r in ["bytes=20-", "bytes=-0", "bytes=5-4", "bytes=0-2,9-10"]:
            with self.assertRaises(ValueError):
                interval(r, 20)
