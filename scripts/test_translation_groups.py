import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import finish_catalog_eight as f
import watch_translations as watch


class GroupsTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.main = Path(tmp.name) / "catalog-eight"
        self.pt = self.main.with_name("catalog-portuguese")
        for root in (self.main, self.pt):
            (root / "full").mkdir(parents=True)
            (root / "full/manifest.json").write_text('{"requests": 16793}')
        self.enter_patch(patch.object(watch, "ROOT", self.main))
        self.enter_patch(patch.object(f.c, "PORTUGUESE", self.pt))

    def enter_patch(self, context):
        context.start()
        self.addCleanup(context.stop)

    def test_staging_and_completion(self):
        report = {
            "planned": 10,
            "reserved": 10,
            "batch_completed": 10,
            "reviewed": 10,
            "accepted": 9,
            "held": 1,
            "repaired": 1,
            "complete": True,
            "jobs": {"test": "completed"},
            "estimated_batch_usd": 1,
            "estimated_standard_usd": 0.2,
        }
        (self.main / "progress.json").write_text(json.dumps(report))
        self.assertEqual(watch.combined().state, "STAGED")
        self.assertFalse((self.pt / "progress.json").exists())
        report.update(estimated_batch_usd=3, complete=False)
        (self.pt / "progress.json").write_text(json.dumps(report))
        view = watch.combined()
        self.assertNotEqual(view.state, "COMPLETE")
        lines = ["".join(t for t, _ in row) for row in view.layout(79)]
        text = "\n".join(lines)
        self.assertIn("$1.200", text.split("BRAZILIAN")[0])
        self.assertIn("$3.200", text.split("BRAZILIAN")[1])
        self.assertIn("catalog-portuguese/holds.json", text)
        report.update(complete=True)
        (self.pt / "progress.json").write_text(json.dumps(report))
        self.assertEqual(watch.combined().state, "COMPLETE")

    @patch.object(f.c, "submit")
    def test_portuguese_window(self, submit):
        expected = {str(i): "hash" for i in range(6000)}
        f.refill(self.pt, expected, Mock())
        submit.assert_called_once_with(self.pt, self.pt / "full", 1000)
        submit.reset_mock()
        job = self.pt / "jobs/one"
        job.mkdir(parents=True)
        (job / "job.json").write_text(
            json.dumps({"id": "one", "reserved": dict(list(expected.items())[:5000])})
        )
        for status in ["validating", "in_progress", "completed"]:
            (job / "status.json").write_text(json.dumps({"status": status}))
            f.refill(self.pt, expected, Mock())
            self.assertEqual(submit.call_count, int(status == "completed"))
