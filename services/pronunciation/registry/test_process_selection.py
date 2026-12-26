import unittest
from unittest.mock import patch

import numpy as np

import process_selection as worker


class ProcessingTests(unittest.TestCase):
    def test_preserve_reviewed_coordinates(self):
        args = (("original", 1, "master"), "en", "First. Second.")
        item = {"text": "Second.", "processed_range": [1200, 3200]}
        self.assertEqual(
            worker.isolate(*args, item, None, np.zeros(3200), [1, 2], None),
            (1200, 3200),
        )
        with self.assertRaisesRegex(ValueError, "cut_drift"):
            worker.isolate(*args, item, None, np.zeros(3300), [1, 2], None)

    def test_overlapping_windows(self):
        x = np.zeros(worker.RATE * 40)
        text = " ".join(["word"] * 40)
        marks = [[i, i + 1, 1] for i in range(29)]
        with patch.object(worker, "times", side_effect=[marks, marks]):
            self.assertEqual(
                [m[0] for m in worker.marks_for(x, "en", text)], list(range(40))
            )
        with patch.object(
            worker,
            "times",
            side_effect=[marks, [[i + 0.5, i + 1, 1] for i in range(29)]],
        ), self.assertRaisesRegex(ValueError, "window_disagreement"):
            worker.marks_for(x, "en", text)

    def test_no_partial_paragraph(self):
        r = {
            "words": [],
            "sentences": [{"state": "neighbor_review"}],
            "paragraph": {"state": "process", "sequence": [0]},
        }
        self.assertEqual(
            worker.paragraph(r),
            [{"hold": "neighbor_review"}, {"hold": "sequence_incomplete"}],
        )


class HighlightTests(unittest.TestCase):
    def test_coincident_starts(self):
        self.assertEqual(
            worker.cue_groups([0, 2400, 2400, 5400], 6600),
            ([0, 2400, 5400], [[0, 1], [1, 3], [3, 4]]),
        )

    def test_short_positive_interval(self):
        self.assertEqual(worker.cue_groups([0, 480, 720], 800)[0], [0, 480, 720])

    def test_terminal_cue_and_invalid_order(self):
        self.assertEqual(worker.cue_groups([0, 480, 800], 800)[1], [[0, 1], [1, 3]])
        with self.assertRaises(ValueError):
            worker.cue_groups([0, 480, 240], 800)
