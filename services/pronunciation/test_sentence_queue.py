import base64
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sentence_queue as sq
from fleet import Fleet
from test_fleet import sound


class SentenceQueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.v = "esESm12-v1"
        slow = patch.object(sq, "pace", return_value={self.v: 0.06})
        slow.start()
        self.addCleanup(slow.stop)
        self.db = sqlite3.connect(self.root / "queue.db")
        self.addCleanup(self.db.close)
        with self.db:
            sq.initialize(self.db)
        self.one = self.example("Una oración completa. " * 12)
        with self.db:
            sq.stage(self.db, self.one)
        self.f = Fleet(self.root, self.root)
        self.addCleanup(self.f.db.close)
        self.f.register("test", "token")
        with self.f.db:
            self.f.db.execute("update workers set stage='active',session='x'")

    def example(self, t):
        key = sq.identity("es", self.v, t)
        return {
            key: json.dumps(
                {
                    "id": key,
                    "lang": "es",
                    "voice": self.v,
                    "reference": self.v + "w",
                    "text": t,
                    "characters": len(t),
                    "allow_split": False,
                    "retry": "whole_only",
                    "status": "offline_only",
                    "lane": "first_batch",
                    "flags": [],
                    "estimated_seconds": 16,
                    "occurrences": [
                        {"units": [1, 2], "location": ["book", 1, "es", 0]}
                    ],
                }
            )
        }

    def call(self, route, **data):
        with self.f.db:
            return self.f.handle("test", "token", "x", route, data)

    def test_retry_and_receipt(self):
        seeds = set()
        for i in range(3):
            j = self.call("next")
            self.assertFalse(j["split"])
            self.assertEqual(
                j["items"][0][2:], [self.v + "w", "Una oración completa. " * 12]
            )
            seeds.add(j["seed"])
            if i < 2:
                self.call("event", event="oom", test=j["id"])
        self.assertEqual(len(seeds), 3)
        key = j["items"][0][:2]
        metrics = {
            "event": "batch",
            "test": j["id"],
            "keys": [key],
            "bad": [False],
            "seconds": 1,
            "seed": j["seed"],
            "non_streaming": True,
        }
        for opts in [{}, {"split": True}]:
            with self.assertRaises(ValueError):
                self.call("event", options=opts, **metrics)
        self.call("event", options={"split": False}, **metrics)
        self.call(
            "audio", test=j["id"], clips=[key + [base64.b64encode(sound(12)).decode()]]
        )
        self.call("event", event="uploaded", test=j["id"])
        with self.db:
            sq.stage(self.db, self.one)
        self.assertEqual(
            self.db.execute(
                "select state,reference from jobs join takes on jobs.id=takes.job and jobs.sha=takes.sha"
            ).fetchone(),
            ("accepted", self.v + "w"),
        )
        self.assertIn("wait", self.call("next"))

    def test_quarantine(self):
        for _ in range(3):
            j = self.call("next")
            self.assertFalse(j["split"])
            self.call("event", event="uploaded", test=j["id"])
        with self.db:
            sq.stage(self.db, self.one)
        self.assertEqual(
            self.db.execute("select state from jobs").fetchone()[0], "quarantine"
        )

    def test_selection_and_integrity(self):
        extra = {}
        for i in range(9):
            extra.update(self.example(f"Texto {i}. " * 32))
        with self.db:
            sq.stage(self.db, extra)
        self.assertEqual(len(self.call("next")["items"]), 7)
        with self.assertRaises(ValueError), self.db:
            sq.stage(self.db, self.one)
        with self.assertRaises(ValueError), self.db:
            self.db.execute("update units set text='changed' where id=2")
            sq.check(self.db)

    def test_holds(self):
        r = json.loads(next(iter(self.one.values())))
        for key, value in [
            ("lane", "boundary_check"),
            ("characters", 714),
            ("text", "M.D."),
            ("estimated_seconds", 47),
        ]:
            self.assertTrue(sq.hold({**r, key: value}, sq.pace(), True))
        self.assertTrue(sq.hold({**r, "lane": "shared_block"}, sq.pace(), False))
        with self.assertRaises(ValueError):
            sq.validate({**r, "allow_split": True})

    def test_open_groups(self):
        with self.db:
            self.db.execute("insert into charges values('x',0,null,.127)")
        with self.assertRaises(ValueError), self.db:
            sq.stage(self.db, self.one)
