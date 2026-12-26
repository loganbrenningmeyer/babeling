import unittest

import numpy as np
from acoustic_edges import boundary, locate
from acoustic_report import check


class AcousticTests(unittest.TestCase):
    def setUp(self):
        self.job = {
            "unit": 1,
            "lang": "es",
            "state": "accepted",
            "attempt": 0,
            "text": "Así es. Dijo él.",
        }
        self.use = {
            "unit": 1,
            "location": ["demo", 1, "es", 1],
            "text": "Así es.",
            "receipt_hold": False,
        }
        self.m = {
            "marks": [[0, 0.25, 0.9], [0.25, 0.75, 0.9], [0.75, 1, 0.9], [1, 1.5, 0.9]]
        }
        self.p = {
            "points": [0, 6000, 18000, 24000],
            "samples": 36000,
            "edges": {"2": {"sample": 15600}},
        }

    def result(self):
        return check(self.job, self.m, self.p, self.use)

    def test_paired_click(self):
        first = self.result()
        self.use["text"] = "Dijo él."
        second = self.result()
        self.assertEqual(first["range"][1], second["range"][0])
        self.assertEqual(first["word_starts"], [0, 6000])
        self.assertEqual(second["word_starts"], [0, 8400])

    def test_whole_prompt(self):
        self.use["text"] = self.job["text"]
        self.assertEqual(self.result()["range"], [0, 36000])

    def test_untrusted(self):
        self.job["state"] = "pending"
        self.assertEqual(self.result()["action"], "wait")
        self.job.update(state="accepted", attempt=2)
        self.assertEqual(self.result()["reason"], "receipt")
        self.job["attempt"] = 0
        self.m["marks"][2][2] = 0
        self.assertEqual(self.result()["reason"], "uncertain_edge")
        self.m["marks"][2] = [0.75, 0.75, 0.9]
        self.assertEqual(self.result()["reason"], "compressed_alignment")

    def test_hold_bad_cue(self):
        self.p["points"][1] = 15602
        self.assertEqual(self.result()["reason"], "highlight_timing")

    def test_distinct_recommendations(self):
        for why, expected in [
            ("no_clear_pause", "consider_take"),
            ("short_pause", "consider_take"),
            ("weak_neighbor", "hold"),
            ("competing_pauses", "hold"),
        ]:
            self.p["edges"]["2"] = {"hold": why}
            self.assertEqual(self.result()["action"], expected)

    def test_signal(self):
        energy = np.ones(400) * 0.01

        def find():
            return boundary(energy, [0, 0.5, 1, 1.6], 2, 2)

        self.assertEqual(find()["hold"], "no_clear_pause")
        energy[180:192] = 0
        self.assertEqual(find()["hold"], "short_pause")
        energy[180:200] = 0
        self.assertEqual(find(), {"sample": 22800, "quiet_ms": 100})
        energy[145:160] = 0
        self.assertEqual(find()["hold"], "competing_pauses")
        energy[:200] = 0
        self.assertEqual(find()["hold"], "weak_neighbor")

    def test_unique_whole_words(self):
        self.assertIsNone(locate("Oui! Oui!", "Oui!"))
        self.assertIsNone(locate("testing.", "test"))
        self.assertEqual(locate("Oui! Non.", "Non."), (1, 2))
