import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import process_selection as worker
import mfa_provider
import quality


class MfaOnlyTests(unittest.TestCase):
    def test_cached_invalid(self):
        with tempfile.TemporaryDirectory() as folder:
            provider = mfa_provider.Provider(Path(folder), {})
            provider.save("sha", "deDE", "Hallo", [[0, 1, "other"]], "test")
            self.assertIsNone(provider.get("sha", "deDE", "Hallo")[0])
            self.assertIsNone(provider.get("sha", "deDE", "changed"))
            self.assertIsNone(provider.get("sha", "other", "Hallo"))
            provider.db.close()

    def test_pair(self):
        ref = ("original", 1, "sha")
        r = {
            "voice": "itIT",
            "sentences": [
                {"state": "needs_isolation", "parent": ref},
                {"state": "neighbor_review", "parent": ref},
            ],
            "paragraph": {"state": "blocked"},
        }
        with (
            patch.object(worker, "provider") as provider,
            patch.object(worker, "texts", {ref: "A. B."}, create=True),
            patch.object(worker, "clip_for") as render,
        ):
            provider.get.return_value = ([[0, 1, 1]], "test")
            render.side_effect = [{"bounds": [0, 10]}, ValueError("short_pause")]
            self.assertFalse(worker.aligned_items(r))
            render.side_effect = [{"bounds": [0, 10]}, {"bounds": [10, 20]}]
            self.assertEqual(len(worker.aligned_items(r)), 2)
            r["sentences"][0] = {"state": "process_cut", "take": ref}
            render.side_effect = [{"bounds": [0, 10]}, {"bounds": [10, 20]}]
            self.assertEqual(len(worker.aligned_items(r)), 2)

    def test_approved_range_is_reference_only(self):
        item = {
            "state": "process_cut",
            "take": ["original", 1, "sha"],
            "tokens": [0, 1],
            "timeline": "base",
            "processed_range": [0, 200],
        }
        clip = {
            "master": "sha",
            "timeline": "mfa345",
            "bounds": [0, 210],
            "starts": [0],
            "samples": 210,
            "tokens": [[0, 1]],
        }
        with patch.object(quality, "media", return_value=None):
            self.assertEqual(
                quality.assess(item, {"clips": [clip]}, "sentence"),
                ("verified", "automatic_cut"),
            )

    def test_network_retry_does_not_record_alignment_failure(self):
        import subprocess

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = mfa_provider.Provider(root, {})
            with (
                patch.object(
                    mfa_provider,
                    "remote",
                    side_effect=[
                        subprocess.TimeoutExpired("ssh", 10),
                        ({}, {"sha": [[0, 1, "hallo"]]}),
                    ],
                ),
                patch.object(mfa_provider.time, "sleep") as sleep,
            ):
                db.prepare([(("original", 1, "sha"), "deDE", "Hallo")])
                sleep.assert_called_once_with(30)
            self.assertEqual((root / "alignment-failures.jsonl").read_text(), "")
            self.assertTrue(db.get("sha", "deDE", "Hallo")[0])
            db.db.close()

    def test_missing_output_does_not_invoke_whisper(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = mfa_provider.Provider(root, {})
            ref = ("original", 2, "missing")
            with patch.object(
                mfa_provider, "remote", return_value=({}, {"sha": [[0, 1, "hallo"]]})
            ):
                db.prepare(
                    [
                        (("original", 1, "sha"), "deDE", "Hallo"),
                        (ref, "deDE", "Guten Tag"),
                    ]
                )
            self.assertIn(
                "missing_output", (root / "alignment-failures.jsonl").read_text()
            )
            r = {
                "words": [],
                "voice": "deDE",
                "sentences": [{"take": ref, "state": "process"}],
                "paragraph": {"state": "blocked"},
            }
            with (
                patch.object(worker, "provider", db),
                patch.object(worker, "texts", {ref: "Guten Tag"}, create=True),
                patch.object(worker, "clip_for") as render,
            ):
                self.assertEqual(worker.paragraph(r)[0]["hold"], "mfa_missing_output")
                render.assert_not_called()
            db.db.close()
