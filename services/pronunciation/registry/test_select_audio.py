import unittest

from select_audio import Registry, digest


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.loc = ("book", 1, "en", 0)
        self.raw = "One. Two."
        self.sha = digest(self.raw.encode())
        self.rows = [
            [0, "revision"],
            [3, *self.loc, "pane", "build", self.sha, 8, 12, None],
            [1, "original", 1, "master", "en", "v", "passage", self.raw, 10, 0, None],
        ]
        self.page = [*self.loc, self.raw, [[0, 10, 8, 12]], [0, 5], [0, 3, 5, 8, 9]]

    def test_isolation(self):
        (record,) = Registry(self.rows).build(self.page)
        self.assertEqual(record["paragraph"]["take"][2], "master")
        self.assertEqual(
            [s["tokens"] for s in record["sentences"]], [[8, 10], [10, 12]]
        )
        for s in record["sentences"]:
            self.assertEqual(s["state"], "needs_isolation")
            self.assertNotIn("take", s)

    def test_priority_and_stale_text(self):
        occurrence = {
            "location": self.loc,
            "source_sha": self.sha,
            "units": [10],
            "tokens": [8, 10],
        }
        self.rows.extend(
            [
                [
                    1,
                    "sentence-v1",
                    1,
                    "new",
                    "en",
                    "v",
                    "sentence",
                    "One.",
                    None,
                    0,
                    [occurrence],
                ],
                [1, "original", 2, "old", "en", "v", "passage", "One.", 11, 0, None],
            ]
        )
        (record,) = Registry(self.rows).build(self.page)
        self.assertEqual(record["sentences"][0]["take"], ("sentence-v1", 1, "new"))
        self.assertEqual(record["paragraph"]["state"], "blocked")
        occurrence["source_sha"] = "stale"
        with self.assertRaisesRegex(ValueError, "Replacement drift"):
            list(Registry(self.rows).build(self.page))

    def test_no_splicing(self):
        self.page[5] = [[0, 10, 8, 10], [5, 11, 10, 12]]
        self.page[6] = [0]
        self.rows[2][7] = "One."
        self.rows.append(
            [1, "original", 2, "other", "en", "v", "passage", "Two.", 11, 0, None]
        )
        (record,) = Registry(self.rows).build(self.page)
        self.assertEqual(record["sentences"][0]["state"], "needs_whole_take")
        self.assertEqual(record["paragraph"]["state"], "blocked")

    def test_quarantine(self):
        r = Registry(self.rows)
        owners = [(8, 9, "27"), (9, 10, "th"), (10, 11, "Th"), (11, 12, "II")]
        policies = [
            ("word", 8, 10, "th", "group", None, "27th", None),
            ("word", 10, 11, "Th", "context_only", None, None, None),
            ("word", 11, 12, "II", "number", "two", None, None),
        ]
        r.exact["v", "word", "th"] = (("original", 4, "fragment"), 0)
        r.exact["other", "word", "two"] = (("original", 5, "wrong"), 0)
        group, fragment, number = list(r.words("v", owners, policies))
        self.assertEqual(group["tokens"], [8, 10])
        self.assertEqual(group["state"], "missing")
        self.assertEqual(fragment["state"], "suppressed")
        self.assertEqual(number["state"], "missing")

    def test_cut_gate(self):
        c = {
            "location": list(self.loc),
            "source_sha": self.sha,
            "unit": 10,
            "job": 1,
            "master": "master",
            "text": "One.",
            "voice": "v",
            "tokens": [8, 10],
            "action": "listen",
            "block_ready_for_listening": False,
            "timeline": "base",
            "range": [0, 100],
            "word_starts": [0],
        }
        self.rows.append([4, *self.loc, "acoustic", c])

        def first():
            return next(Registry(self.rows).build(self.page))["sentences"][0]

        self.assertEqual(first()["state"], "neighbor_review")
        c["block_ready_for_listening"] = True
        self.assertEqual(first()["state"], "listen")
        self.rows[-1][-2] = "approved_cut"
        c["human_review"] = "split_approved"
        self.assertEqual(first()["state"], "process_cut")
        c["master"] = "other"
        with self.assertRaisesRegex(ValueError, "Stale cut"):
            first()
