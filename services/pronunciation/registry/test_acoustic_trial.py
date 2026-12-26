import catalog  # noqa: F401, I001
import unittest

import numpy as np
from acoustic_edges import boundary

from acoustic_trial import choose, gaps


class AcousticTrial(unittest.TestCase):
    def test_conflicting_gaps(self):
        e = np.ones(250)
        e[110:121] = e[130:150] = 0
        args = (e, [0, 0.75, 1], 1, 30000)
        self.assertFalse(gaps(*args, "control"))
        self.assertEqual(gaps(*args, "filter"), [(15600, 18000)])
        e[100:121] = 0
        self.assertIsNone(choose(gaps(*args, "filter"), [], None, "filter"))

    def test_joint(self):
        gaps1 = [(0, 2400), (3600, 6000)]
        self.assertEqual(choose(gaps1, [(120, 2400)], None, "joint"), 1260)
        self.assertIsNone(choose(gaps1, [(600, 2400)], None, "joint"))
        self.assertIsNone(choose(gaps1, gaps1, None, "joint"))
        self.assertEqual(choose(gaps1, [], 960, "joint"), 960)
        self.assertIsNone(choose(gaps1, [], 959, "joint"))

    def test_control_matches_renderer(self):
        rng = np.random.default_rng(81)
        for _ in range(500):
            e = rng.choice([0.0, 0.0002, 0.001], size=250)
            for u in rng.integers(50, 185, size=2):
                e[u : u + rng.integers(5, 35)] = 0
            pts = [0.0, rng.uniform(0.4, 0.9), 1.0]
            expected = boundary(e, pts, 1, 1.25).get("sample")
            self.assertEqual(
                choose(gaps(e, pts, 1, 30000, "control"), [], None, "control"), expected
            )
