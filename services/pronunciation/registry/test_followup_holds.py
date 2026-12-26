import tempfile
import unittest
from pathlib import Path

import followup_holds as f


def clip(sha, bounds):
    return {"sha": sha, "bounds": bounds}


class FollowupTests(unittest.TestCase):
    def test_verified_clip_is_never_lost_or_moved(self):
        original = [{"clips": [clip("a", [0, 5])]}, {"hold": "x"}]
        before = [[0, 1, "verified", ""], [1, 2, "failed", ""]]
        same = {0: clip("b", [0, 5]), 1: clip("c", [5, 9])}
        self.assertEqual(f.damaged(before, before, original, same, 0, set()), set())
        moved = {0: clip("b", [0, 6])}
        self.assertEqual(f.damaged(before, before, original, moved, 0, set()), {0})
        self.assertEqual(f.damaged(before, before, original, moved, 0, {0}), set())
        lost = [[0, 1, "uncertain", ""], before[1]]
        self.assertEqual(f.damaged(before, lost, original, {}, 0, set()), {0})

    def test_sequence_paragraph_follows_sentences(self):
        row = {
            "words": [],
            "sentences": [{}, {}],
            "paragraph": {"state": "process", "sequence": [0, 1]},
        }
        original = [{"clips": [clip("a", None)]}, {"hold": "x"}, {"hold": "y"}]
        new = {1: clip("b", None)}
        self.assertEqual(
            [c["sha"] for c in f.merge(row, original, new, set())[2]["clips"]], ["a", "b"]
        )
        self.assertEqual(f.merge(row, original, new, {1})[2], {"hold": "y"})

    def test_summary_keeps_every_sequence_clip(self):
        change = {"previous": "x", "recovered": True, "reason": "sequence",
                  "clips": [clip("a", None), clip("b", None)]}
        report = f.summarize([{"page": [0, "it"], "changes": [change]}])
        self.assertEqual((report["sequences"], report["aligner"]), (1, {}))

    def test_resume_redoes_errors_and_torn_lines(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "patches.jsonl"
            path.write_text('{"par": 1}\n{"par": 2, "error": "x"}\n{"par": 3')
            self.assertEqual(f.saved(path), [{"par": 1}])


if __name__ == "__main__":
    unittest.main()
