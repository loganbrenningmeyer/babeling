import unittest

from replay_holds import assess, classify


class ReplayTests(unittest.TestCase):
    def test_shared_failure(self):
        self.assertEqual(
            list(assess([[0, 5], [5, 9], None, [15, 20]], 20)),
            ["review", "hold_edge", "failed_cut", "hold_edge"],
        )

    def test_overlap_gap_and_outer_edges(self):
        for start in (4, 6):
            self.assertEqual(list(assess([[0, 5], [start, 9]], 9)), ["hold_edge"] * 2)
        self.assertEqual(list(assess([[1, 5], [5, 8]], 9)), ["hold_edge"] * 2)

    def test_never_transfer_intervals(self):
        a = dict(master="a", text="Ciao", voice="v", intervals=[[0, 1, "addio"]])
        b = dict(master="b", text="Addio", voice="v", intervals=[])
        self.assertEqual(
            [r["diagnosis"] for r in classify([a, b])], ["other_transcript", "empty"]
        )
        self.assertEqual(
            next(classify([a, dict(b, voice="w")]))["diagnosis"], "different_text"
        )
        self.assertEqual(a["intervals"], [[0, 1, "addio"]])
