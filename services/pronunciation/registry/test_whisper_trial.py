import unittest

from offline_alignment import conflict, relax


class Fallback(unittest.TestCase):
    def test_boundary(self):
        x = {"master": "a", "clock": "a", "bounds": [0, 5]}
        self.assertFalse(conflict(0, x, 1, dict(x, bounds=[5, 8])))
        self.assertTrue(conflict(0, x, 1, dict(x, bounds=[5, 8], clock="b")))
        self.assertTrue(conflict(0, x, 1, dict(x, bounds=[6, 8])))
        self.assertTrue(conflict(2, dict(x, bounds=[4, 8]), 0, x))

    def test_only_cues(self):
        marks = [
            [0, 0.1, 1],
            [0.2, 0.3, 1],
            [0.35, 0.36, 1],
            [0.4, 0.5, 1],
            [0.6, 0.7, 1],
        ]
        ev = {
            "points": [0, 4800, 8400, 9600, 14400],
            "samples": 16800,
            "edges": {"1": {"sample": 3600}, "4": {"sample": 13200}},
        }
        self.assertEqual(relax(marks, ev, 1, 4), (3600, 13200))
        ev["edges"]["1"] = {"hold": "short_pause"}
        with self.assertRaisesRegex(ValueError, "short_pause"):
            relax(marks, ev, 1, 4)
        marks[1][1] = 0.21
        with self.assertRaisesRegex(ValueError, "compressed_alignment"):
            relax(marks, ev, 1, 4)

    def test_strict_then_coarse(self):
        from unittest.mock import patch

        import offline_alignment as a

        for reason, calls in [
            ("compressed_alignment", [a.W, a.M]),
            ("weak_neighbor", [a.W, a.W]),
        ]:
            results = {0: {"reason": reason, "attempts": {}}}
            with patch.object(
                a,
                "render",
                side_effect=[ValueError("highlight_timing"), {"bounds": None}],
            ) as render:
                a.rescue(
                    {}, [{}], {0: ("ref", "voice", "text")}, {}, results, None, None
                )
            self.assertEqual([call.args[4] for call in render.call_args_list], calls)
            self.assertEqual(results[0]["stage"], 2)

    def test_preserve_primary_and_mapping_holds(self):
        from unittest.mock import patch

        import offline_alignment as a

        row = {"voice": "itITf-v5", "sentences": [{}], "paragraph": {}}
        primary = {0: {"bounds": None, "sha": "unchanged"}}
        failures = {1: "token_mismatch"}
        with (
            patch.object(a.independent_cuts, "aligned_items", return_value=primary),
            patch.object(a, "render") as render,
        ):
            result = a.aligned_items(row, failures)
        render.assert_not_called()
        self.assertEqual(result[0]["sha"], "unchanged")
        self.assertEqual(failures, {1: "token_mismatch"})
