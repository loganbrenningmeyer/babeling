import unittest

from consolidate_first import resolve


class Consensus(unittest.TestCase):
    def setUp(self):
        self.job = {
            "state": "accepted",
            "attempt": 0,
            "lang": "en",
            "unit": 1,
            "text": "Hello. Yes.",
        }
        self.row = {
            "action": "hold",
            "text": "Hello.",
            "location": ["book", 1, "en", 0],
            "unit": 1,
        }
        self.old = {"edges": {"1": {"sample": 12000}}}
        self.new = {
            "marks": [[0, 0.5, 0.9], [0.5, 1, 0.9]],
            "processed": {
                "points": [0, 12000],
                "samples": 24000,
                "edges": {"1": {"sample": 12600}},
            },
        }

    def run_check(self):
        return resolve(self.row, self.job, self.old, self.new)

    def test_agree(self):
        self.assertEqual(self.run_check()["range"], [0, 12600])
        self.old["edges"]["1"]["sample"] = 9000
        self.assertEqual(self.run_check()["reason"], "cut_disagreement")

    def test_same_edge(self):
        self.new["processed"]["edges"]["1"] = {"hold": "short_pause"}
        self.row["action"] = "consider_take"
        self.assertEqual(self.run_check()["action"], "hold")
        self.old["edges"]["1"] = {"hold": "no_clear_pause"}
        self.assertEqual(self.run_check()["failed_edges"], ["1"])

    def test_no_automatic_promotion(self):
        self.row["reason"] = "asr_review"
        self.assertEqual(self.run_check()["action"], "hold")
        self.row.pop("reason")
        self.new["marks"][0][1] = 0.02
        self.assertEqual(self.run_check()["reason"], "compressed_alignment")


class PauseTests(unittest.TestCase):
    def test_clipped_and_competing(self):
        import numpy as np
        from pause_first import full_gap

        e = np.ones(650) * 0.01
        e[335:443] = 0
        p = {"points": [27840, 58560, 62880]}
        self.assertEqual(full_gap(e, p, "1"), {"sample": 46680, "quiet_ms": 540})
        e[450:470] = 0
        self.assertIsNone(full_gap(e, p, "1"))
        e[:443] = 0
        self.assertIsNone(full_gap(e, p, "1"))
