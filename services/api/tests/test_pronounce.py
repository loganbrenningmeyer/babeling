import unittest

import numpy as np

from api.routes.pronounce import pause_cut


class PauseCutTest(unittest.TestCase):
    # At 1 kHz each sample represents 1 ms.
    def test_late_mark_keeps_quiet_onset_after_colon(self):
        samples = np.repeat([4000, 0, 95, 4000], [200, 350, 90, 210])
        self.assertEqual(pause_cut(samples, 1000, marked_start=0.78), 500)

    def test_requires_one_unambiguous_pause(self):
        for levels, lengths in [
            ([4000], [800]),
            ([4000, 0, 4000, 0, 4000], [160, 180, 160, 180, 160]),
            ([0, 4000], [180, 400]),
            ([4000, 0], [400, 180]),
        ]:
            with self.subTest(lengths=lengths):
                self.assertIsNone(pause_cut(np.repeat(levels, lengths), 1000, marked_start=0.5))

    def test_low_level_noise_in_arabic_cue_gap(self):
        samples = np.repeat([4000, 0, 90, 0, 4000], [650, 150, 20, 180, 550])
        self.assertIsNone(pause_cut(samples, 1000, marked_start=1.0))
        self.assertEqual(pause_cut(samples, 1000, marked_start=1.0, silence_db=-45), 950)
