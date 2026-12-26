import unittest
from unittest.mock import patch

import independent_cuts as cuts
import quality

p = cuts.p
REF = ("original", 1, "master")


def cut(a, b):
    return {
        "bounds": [a, b],
        "timeline": "mfa345",
        "master": "master",
        "tokens": [[0, 1]],
        "samples": 100,
        "starts": [0],
        "sha": "example",
        "checked_edges": [{"sample": a, "quiet_ms": 90}, {"sample": b, "quiet_ms": 90}],
    }


def row():
    return {
        "voice": "itIT",
        "words": [],
        "sentences": [
            {"parent": REF, "state": "needs_isolation", "tokens": [0, 1]}
            for _ in range(3)
        ],
        "paragraph": {"take": REF, "state": "process", "tokens": [0, 1]},
    }


class IndependentTests(unittest.TestCase):
    def render(self, results):
        failures = {}
        with (
            patch.object(p, "provider") as provider,
            patch.object(p, "texts", {REF: "A. B. C."}, create=True),
            patch.object(p, "clip_for", side_effect=results),
            patch.object(cuts, "checked_cut", side_effect=lambda *args: args[-1]),
        ):
            provider.get.return_value = ([[0, 1, 1]], "source")
            selected = cuts.aligned_items(row(), failures)
        return selected, failures

    def test_failed_middle_keeps_other_cuts_and_whole(self):
        selected, failures = self.render(
            [
                cut(0, 20),
                ValueError("compressed_alignment"),
                cut(40, 60),
                {"bounds": None},
            ]
        )
        self.assertEqual(set(selected), {0, 2, 3})
        self.assertEqual(failures, {1: "compressed_alignment"})

    def test_disputed_join_confined_to_pair(self):
        for start in (19, 21):
            selected, failures = self.render(
                [cut(0, 20), cut(start, 40), cut(40, 60), {"bounds": None}]
            )
            self.assertEqual(set(selected), {2, 3})
            self.assertEqual(failures, {0: "mfa_neighbor", 1: "mfa_neighbor"})

    def test_overlap_across_failure(self):
        selected, _ = self.render(
            [cut(0, 45), ValueError("short_pause"), cut(40, 60), {"bounds": None}]
        )
        self.assertEqual(set(selected), {3})

    @patch.object(quality, "media", return_value=None)
    def test_independent_edges_and_dependent_sequence(self, _):
        r = row()
        r["paragraph"] = {"tokens": [0, 1], "state": "process", "sequence": [0, 1, 2]}
        a, b = cut(0, 20), cut(40, 60)
        results = [
            {"clips": [a]},
            {"hold": "short_pause"},
            {"clips": [b]},
            {"clips": [a, b]},
        ]
        out = quality.classify(r, results)
        self.assertEqual(
            [x[2] for x in out["sentence"]], ["verified", "uncertain", "verified"]
        )
        self.assertEqual(out["paragraph"][0][3], "component_review")
        a["checked_edges"][1]["quiet_ms"] = 75
        b.pop("checked_edges")
        self.assertEqual(
            [x[2] for x in quality.classify(r, results)["sentence"]], ["uncertain"] * 3
        )

    @patch.object(quality, "media", return_value=None)
    def test_evidence_never_overrides_a_disagreement(self, _):
        results = [
            {"clips": [cut(0, 20)]},
            {"clips": [cut(21, 40)]},
            {"clips": [cut(40, 60)]},
            {"hold": "blocked"},
        ]
        self.assertEqual(
            [x[2] for x in quality.classify(row(), results)["sentence"]],
            ["uncertain", "uncertain", "verified"],
        )

    def test_actual_pause_must_match_cached_clip(self):
        with (
            patch.object(p, "locate", return_value=(0, 1)),
            patch.object(
                p, "timeline", return_value=(None, [0] * 80, [], [1, 2], None)
            ),
            patch.object(
                p,
                "measure",
                return_value={"edges": {"1": {"sample": 21, "quiet_ms": 85}}},
            ),
            self.assertRaisesRegex(ValueError, "edge_drift"),
        ):
            cuts.checked_cut(
                {"location": [0, 0, "it"]}, {"text": "A."}, REF, "A. B.", cut(0, 20)
            )
