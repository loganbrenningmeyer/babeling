import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from local_repair import execute, sha


class LocalRepairTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        Path("worker.py").write_bytes(b"test")
        self.worker = SimpleNamespace(__file__="worker.py")
        self.plan = json.dumps(
            {"worker": sha(b"test"), "items": [["v", "id", "v", "test"]], "refs": {}}
        ).encode()
        Path("repair.json").write_bytes(self.plan)

    def test_bad_retry_and_resume(self):
        seeds = []

        def run():
            request = self.worker.request
            (batch,) = json.loads(request("input", {}))["batches"]
            seeds.append(batch["seed"])
            request(
                "event",
                {
                    "event": "batch",
                    "test": batch["id"],
                    "keys": [["v", "id"]],
                    "bad": [len(seeds) == 1],
                    "options": {},
                    "non_streaming": True,
                },
            )
            request("audio", {"test": batch["id"], "clips": [["v", "id", "dGVzdA=="]]})

        self.worker.run = run
        for _ in range(2):
            execute(self.worker, sha(self.plan))
        self.assertEqual(len(set(seeds)), 2)
        self.assertEqual(len(seeds), 2)
        Path("audio/id.wav").write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            execute(self.worker, sha(self.plan))

    def test_drift(self):
        with self.assertRaises(ValueError):
            execute(self.worker, "wrong")
        Path("worker.py").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            execute(self.worker, sha(self.plan))
