import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from prepare import here

from . import rehearse


class RehearsalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        root = patch.object(rehearse, "root", self.path)
        root.start()
        self.addCleanup(root.stop)
        self.probe = {
            "language": "pt",
            "step": 2,
            "review_only": False,
            "batch_size": 1,
            "allow_split": False,
            "budgets": {"v": ["baseline", {"fits": True}]},
            "spoken": "Tudo bem?",
            "alternate": None,
            "target": None,
        }

    def freeze(self, rows):
        raw = b"".join((json.dumps(row) + "\n").encode() for row in rows)
        policy = {
            f: hashlib.sha256((here / f).read_bytes()).hexdigest()
            for f in (
                "worker.py",
                "silma_worker.py",
                "arabic_policy.py",
                "fleet.py",
                "pipeline_v2/limits.py",
            )
        }
        meta = json.dumps(
            {
                "stage": "2A",
                "files": {"benchmark.jsonl": hashlib.sha256(raw).hexdigest()},
                "policy": policy,
            }
        ).encode()
        d = self.path / hashlib.sha256(meta).hexdigest()
        d.mkdir()
        (d / "summary.json").write_bytes(meta)
        (d / "benchmark.jsonl").write_bytes(raw)
        return d

    def test_changed_input(self):
        d = self.freeze([self.probe])
        (d / "benchmark.jsonl").write_text("")
        with self.assertRaisesRegex(ValueError, "Benchmark drift"):
            rehearse.run(d, "qwen", 2)

    def test_guard(self):
        d = self.freeze([self.probe | {"review_only": True}, self.probe | {"step": 3}])
        with patch.object(
            rehearse.subprocess, "check_output", side_effect=AssertionError
        ):
            rehearse.run(d, "qwen", 3)

    def test_no_split(self):
        d = self.freeze([self.probe | {"allow_split": True}])
        with (
            patch.object(rehearse, "profiles", return_value={"v": []}),
            patch.object(rehearse.expansion, "references", return_value={}),
            self.assertRaisesRegex(ValueError, "Unsafe probe"),
        ):
            rehearse.run(d, "qwen", 2)

    def test_limit_transcript_checks(self):
        from .limit_report import score

        text = "onefollowedbyanotherandfinallytheending"
        self.assertEqual(score(text, text), (1, False))
        self.assertLess(score(text, text[:-12])[0], 0.8)
        self.assertTrue(score(text, text + text)[1])
        self.assertFalse(score(text + text, text + text)[1])

    def test_edge_probes_need_controls(self):
        from . import qwen_limits

        d = self.freeze([self.probe])
        with (
            patch.object(
                qwen_limits.sqlite3,
                "connect",
                side_effect=RuntimeError("missing trial"),
            ),
            self.assertRaisesRegex(RuntimeError, "missing trial"),
        ):
            qwen_limits.run(d, "pt")
