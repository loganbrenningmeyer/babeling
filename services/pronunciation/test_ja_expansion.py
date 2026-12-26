import base64
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import expansion as ex
import ja_queue_qc as qc
import worker
from fleet import Fleet, checked, clip, save
from ja_expansion import lookup
from test_fleet import sound


class JapaneseFleet(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "ja"
        self.store = self.home / "masters"
        self.store.mkdir(parents=True)
        self.folder = self.home / "rehearsal"
        self.voice = next(iter(ex.PAIRS["ja"]))
        self.rows = []
        for i in range(210):
            y = chr(0x30A2 + i % 60) + chr(0x30A2 + i // 60)
            text = "空と空、行った。"
            d = {
                "ja": text,
                "audio_words": [
                    [0, 1, "空", "から"],
                    [2, 3, "空", "そら"],
                    [4, 7, "行った", "いった"],
                ],
                "katakana": y + "。",
                "hiragana": "ああ。",
                "full": "ああ",
            }
            self.rows.append(
                {
                    "book": "x",
                    "page": i,
                    "paragraph": 1,
                    "id": 2,
                    "ja": text,
                    "draft": d,
                }
            )
            if i >= 3:
                d["audio_words"] = [
                    [0, 1, "空", chr(0x3042 + i % 60) + chr(0x3042 + i // 60)]
                ]
        ex.build("ja", "rehearsal", self.rows, {}, "sig", self.folder)
        self.f = Fleet(self.folder, self.store, 1)
        self.db = self.f.db
        self.addCleanup(self.db.close)

    def test_limits(self):
        for japanese, t, sec, fail in [
            (False, "ナ" * 20, 3, True),
            (True, "カラ", 3, True),
            (True, "ナ" * 20, 3, False),
            (True, "ナ" * 20, 5, True),
        ]:
            self.assertEqual(
                bool(checked(sound(sec), "word", t, japanese=japanese)[0]), fail
            )
        self.assertEqual(worker.japanese_cap(True, ["ア"]), 64)
        self.assertGreater(worker.japanese_cap(True, ["ナ" * 40]), 100)
        self.assertEqual(worker.japanese_cap(False, ["ア" * 135]), 675)

    def test_worker(self):
        f = self.f

        def send(route, **payload):
            with self.db:
                return f.handle("w", "secret", "s", route, payload)

        f.register("w", "secret")
        send(
            "event",
            event="start",
            worker_sha256=ex.digest((ex.here / "worker.py").read_bytes()),
            revision=worker.REVISIONS["1.7B"],
            backend="sdpa",
        )
        for label, _, items, *_ in worker.catalog(send("input")):
            send(
                "event",
                event="batch",
                test=label,
                seconds=0.1,
                keys=[i[:2] for i in items],
                bad=[False] * len(items),
            )
        f.tick(time.time())
        job = send("next")
        self.assertEqual(len(job["items"]), 12)
        self.assertEqual(len({i[0] for i in job["items"]}), 1)
        self.assertEqual(job, send("next"))
        items = job["items"]
        event = {
            "event": "batch",
            "test": job["id"],
            "seconds": 1,
            "keys": [i[:2] for i in items],
            "bad": [True] + [False] * 11,
        }
        with self.assertRaises(ValueError):
            send("event", **event)
        send(
            "event",
            **event,
            non_streaming=True,
            temperature=0.55,
            seed=job["seed"],
            token_limit=worker.japanese_cap(
                job["kind"] == "word", [x[3] for x in items]
            ),
        )
        send(
            "audio",
            test=job["id"],
            clips=[[*i[:2], base64.b64encode(sound()).decode()] for i in items],
        )
        send("event", event="uploaded", test=job["id"])
        again = send("next")
        self.assertEqual(len(again["items"]), 1)
        jid = items[0][1]
        self.assertEqual(again["items"][0][1], jid)
        self.assertEqual(
            again["items"][0][3],
            self.db.execute(
                "select alternate from japanese q join jobs j on j.unit=q.unit where j.id=?",
                (jid,),
            ).fetchone()[0],
        )
        f.retry(jid, "bad")
        self.assertEqual(
            self.db.execute("select state from jobs where id=?", (jid,)).fetchone()[0],
            "quarantine",
        )

    def test_occurrences(self):
        with tempfile.TemporaryDirectory() as d:
            ex.build("ja", "full", self.rows, {}, "sig", Path(d))
            db = sqlite3.connect(Path(d) / "queue.db")
            self.addCleanup(db.close)

            def get(a):
                return lookup(db, "x", 0, 1, 2, a, self.voice)

            self.assertIsNone(get(0))
            db.execute("update jobs set state='accepted',sha='a'")
            self.assertNotEqual(get(0)["asset"], get(2)["asset"])
            self.assertEqual(get(4), get(6))
            db.execute("update japanese set alternate='oops'")
            with self.assertRaises(ValueError):
                ex.check(db, "ja", "full", "sig")

    def test_screen(self):
        row = (1, "sha", 1, 0, "word", "から", None)
        model = lambda s: {"sha": {"sha": "sha", "heard": s}}
        self.assertTrue(qc.classify(row, [model("そら"), model("から")])["retry"])
        self.assertFalse(qc.classify(row, [model("から"), model("そら")])["retry"])
        db = self.db
        db.execute("update jobs set state='accepted',sha='sha' where id=1")
        qc.requeue(db, {"flags": [{"id": 1, "sha": "sha", "retry": True}]})
        self.assertEqual(db.execute("select sha from prior_ja").fetchone()[0], "sha")
        self.assertEqual(
            db.execute("select attempt from jobs where id=1").fetchone()[0], 1
        )

    def test_preflight_and_worker_drift(self):
        self.f.register("preflight", "password")
        self.assertEqual(
            self.f.handle(
                "preflight", "password", "verify", "event", {"event": "start"}
            ),
            {},
        )
        self.f.register("old", "password")
        self.assertEqual(
            self.f.handle("old", "password", "s", "event", {"event": "start"}),
            {"stop": True},
        )

    def test_approval(self):
        db = self.db
        audio = checked(sound(), "word", "test")[1]
        sha = ex.digest(audio)
        save(clip(self.store, sha), audio)
        with db:
            db.executemany(
                "insert into meta values(?,?)",
                [("store", str(self.store)), ("image", "pinned")],
            )
            db.execute("update jobs set state='accepted',sha=?,seconds=1", (sha,))
        args = SimpleNamespace(
            expansion="ja",
            priority="low",
            budget=0.5,
            slots=1,
            candidates=2,
            store=self.store,
            folder=self.folder,
            port=57854,
        )
        with (
            patch.object(ex, "OUT", self.home.parent),
            patch.object(ex, "worker_image", return_value="pinned"),
            patch.object(ex, "inputs", return_value=([], [], {}, "sig")),
        ):
            self.assertEqual(ex.validate_launch(db, args), "sig")
            args.budget = 0.51
            with self.assertRaises(ValueError):
                ex.validate_launch(db, args)
            args.budget = 0.5
            args.port = 57851
            with self.assertRaises(ValueError):
                ex.validate_launch(db, args)
            args.port = 57854
            prior = sqlite3.connect(self.folder / "queue.db")
            self.addCleanup(prior.close)
            ex.save(
                self.folder / "screen.json",
                {
                    "signature": "sig",
                    "receipts": ex.identity(qc.receipts(prior, self.store)),
                    "flags": [],
                },
            )
            with patch.object(qc, "OUT", self.home.parent):
                ex.review("ja", "sig", "review")
                with self.assertRaises(FileNotFoundError):
                    ex.review("ja", "sig", "approve")
                template = ex.read(self.folder / "signoff-template.json")
                ex.save(self.folder / "signoff.json", template)
                with self.assertRaises(ValueError):
                    ex.review("ja", "sig", "approve")
                ex.save(
                    self.folder / "signoff.json",
                    {k: True if v is False else v for k, v in template.items()},
                )
                ex.review("ja", "sig", "approve")
                args.folder = self.home / "full"
                ex.build("ja", "full", self.rows, {}, "sig", args.folder)
                full = sqlite3.connect(args.folder / "queue.db")
                self.addCleanup(full.close)
                self.assertEqual(ex.validate_launch(full, args), "sig")
                clip(self.store, sha).write_bytes(b"bad")
                with self.assertRaises(ValueError):
                    ex.validate_launch(full, args)

    def test_restore(self):
        raw = checked(sound(), "word", "test")[1]
        sha = ex.digest(raw)
        save(clip(self.store, sha), raw)
        self.db.execute(
            "update jobs set state='accepted',sha=?,seconds=1,bytes=? where id=1",
            (sha, len(raw)),
        )
        qc.requeue(self.db, {"flags": [{"id": 1, "sha": sha, "retry": True}]})
        with self.assertRaises(ValueError):
            qc.restore(self.db, self.store, {"1": sha})
        self.db.execute("update jobs set state='quarantine' where id=1")
        qc.restore(self.db, self.store, {"1": sha})
        self.assertEqual(
            tuple(self.db.execute("select state,sha from jobs where id=1").fetchone()),
            ("accepted", sha),
        )
