from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.lexicon import enrich as e, enrich_run as run, verification as v


class Hybrid(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.root = root / "run"
        self.base = root / "base.sqlite"
        with sqlite3.connect(self.base) as db:
            db.executescript(
                """PRAGMA user_version=3;
            CREATE TABLE dict_entries(lang,lemma,pos,gloss_lang,source_id,spelling,ipa,senses_json);"""
            )
            db.execute(
                "INSERT INTO dict_entries VALUES('en','bank','noun','en',1,'bank',NULL,?)",
                (e.compact([dict(ordinal=i, gloss=str(i)) for i in range(5)]),),
            )
        db.close()
        plan = root / "plan.sqlite"
        e.plan(self.base, plan)
        with sqlite3.connect(plan) as db:
            db.execute("UPDATE seed SET targets='ja',freq=5,books=1")
        db.close()
        run.prepare(self.root, plan, self.base)
        self.db = sqlite3.connect(self.root / "run.sqlite")
        self.addCleanup(self.db.close)

    def stage(self, name):
        path = self.root / name
        run.export(self.db, path, name)
        return path / "0000"

    def replay(self, folder, values):
        key = e.json.loads((folder / "requests.jsonl").read_text())["custom_id"]
        text = e.compact(dict(enumerate(values)))
        body = dict(
            status="completed",
            output=[dict(content=[dict(type="output_text", text=text)])],
        )
        dest = folder / "results.jsonl"
        dest.write_text(
            e.compact(dict(custom_id=key, response=dict(status_code=200, body=body)))
        )
        e.ingest(self.db, folder, dest)

    def test_pipeline(self):
        folder = self.stage("draft")
        values = ["銀行", "岸", "土手", "", "wrong language"]
        self.replay(folder, values)
        self.replay(folder, values)
        with self.assertRaises(ValueError):
            self.replay(folder, ["変更"] * 5)
        with self.assertRaises(ValueError):
            v.complete(self.db)
        with self.assertRaises(ValueError):
            self.stage("contrast")
        strict = self.stage("strict")
        ok = dict(meaning="bank", verdict="OK")
        with self.assertRaises(ValueError):
            self.replay(strict, [ok, True, ok])
        self.assertEqual(self.db.execute("SELECT count(*) FROM audit").fetchone()[0], 5)
        self.replay(strict, [ok, ok, dict(ok, verdict="CHECK")])
        second = self.stage("contrast")
        self.replay(
            second,
            [
                dict(ok, back_translation="bank"),
                dict(ok, back_translation="shore", verdict="SENSE"),
            ],
        )
        v.complete(self.db)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM recovery").fetchone()[0], 4
        )
        dest = self.root / "candidate.sqlite"
        e.publish(self.db, self.base, dest)
        with e.readonly(dest) as db:
            rows = list(
                db.execute("SELECT senses_json FROM dict_entries WHERE gloss_lang='ja'")
            )
            self.assertEqual([e.json.loads(x)[0]["gloss"] for x, in rows], ["銀行"])
        db.close()

    def test_publish_keeps_sense_order(self):
        glosses = ["一番", "二番", "三番", "四番", "五番"]
        self.replay(self.stage("draft"), glosses)
        ok = dict(meaning="bank", verdict="OK")
        self.replay(self.stage("strict"), [ok] * 5)
        self.replay(self.stage("contrast"), [dict(ok, back_translation="bank")] * 5)
        dest = self.root / "ordered.sqlite"
        e.publish(self.db, self.base, dest)
        with e.readonly(dest) as db:
            rows = db.execute(
                "SELECT senses_json FROM dict_entries WHERE gloss_lang='ja' ORDER BY source_id"
            ).fetchall()
            self.assertEqual(len(rows), 1)
            senses = e.json.loads(rows[0][0])
            self.assertEqual([x["gloss"] for x in senses], glosses)
            self.assertEqual([x["ordinal"] for x in senses], list(range(5)))
            self.assertEqual(
                db.execute("SELECT sense,ordinal FROM enrichment ORDER BY sense").fetchall(),
                [(i, i) for i in range(5)],
            )
        db.close()

    def test_review_queries_use_audit_key(self):
        from scripts.lexicon import level75_worker as worker

        self.replay(self.stage("draft"), ["銀行"] * 5)
        seen = []
        self.db.set_trace_callback(seen.append)
        self.stage("strict")
        worker.remaining(self.db, "strict")
        with self.assertRaises(ValueError):
            v.complete(self.db)
        self.db.execute("UPDATE draft SET verdict='accepted'")
        with self.assertRaises(ValueError):
            v.complete(self.db)
        self.db.set_trace_callback(None)
        queries = [q for q in seen if "audit a" in q]
        self.assertGreaterEqual(len(queries), 3)
        for query in queries:
            plan = [r[3] for r in self.db.execute("EXPLAIN QUERY PLAN " + query)]
            self.assertFalse([x for x in plan if x.startswith("SCAN a")], plan)

    def test_partial_retry(self):
        shard = self.stage("draft")
        key = e.json.loads((shard / "requests.jsonl").read_text())["custom_id"]
        path = shard / "results.jsonl"
        path.write_text(e.compact(dict(custom_id=key, response=dict(status_code=500))))
        e.ingest(self.db, shard, path)
        retry = self.root / "retry"
        run.export(self.db, retry, "draft")
        self.assertEqual(
            (retry / "0000/map.jsonl").read_bytes(), (shard / "map.jsonl").read_bytes()
        )
        self.replay(retry / "0000", ["銀行"] * 5)
        with self.assertRaises(ValueError):
            run.export(self.db, self.root / "duplicate", "draft")
        with self.assertRaises(ValueError):
            v.complete(self.db)

    def test_category(self):
        self.assertTrue(
            v.category(["Peter", "name", "de", "deutscher Familienname", "", "피터"])
        )
        self.assertFalse(
            v.category(
                ["Peter", "name", "de", "deutscher Familienname", "", "독일 성씨"]
            )
        )
        self.assertTrue(
            v.category(
                [
                    "que",
                    "conj",
                    "es",
                    "oración subordinada sustantiva",
                    "",
                    "جملة اسمية",
                ]
            )
        )
        self.assertFalse(
            v.category(["Leeds", "name", "en", "hamlet", "", "リーズ（集落）"])
        )


class BatchWorker(unittest.TestCase):
    setUp = Hybrid.setUp
    stage = Hybrid.stage

    def test_hold_after_strict(self):
        from unittest.mock import patch
        from scripts.lexicon import level75_worker as worker

        self.root.joinpath("HOLD_AFTER_STRICT").touch()
        with patch.object(worker, "remaining", return_value=0) as left, patch.object(
            v, "complete"
        ) as complete:
            worker.drive(self.db, self.root)
            self.assertNotIn("contrast", [c.args[1] for c in left.call_args_list])
            complete.assert_not_called()
            self.assertFalse((self.root / "finished").exists())
            (self.root / "HOLD_AFTER_STRICT").unlink()
            worker.drive(self.db, self.root)
            complete.assert_called_once()
            self.assertTrue((self.root / "finished").exists())

    def test_worker_transitions(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from scripts.lexicon import level75_worker as worker

        provider = SimpleNamespace()
        provider.batches = SimpleNamespace(
            retrieve=lambda uid: SimpleNamespace(
                request_counts=SimpleNamespace(completed=1, failed=0),
                status="completed",
                error_file_id=None,
                output_file_id="file",
            )
        )
        result = {}
        provider.files = SimpleNamespace(
            content=lambda uid: SimpleNamespace(text=e.compact(result))
        )
        with patch.object(worker, "ROOT", self.root), patch.object(
            worker, "client", return_value=provider
        ), patch.object(e, "remote") as submit:
            ok = dict(meaning="test", verdict="OK")
            for stage, values in [
                ("draft", ["銀行", "岸", "土手", "", "oops"]),
                ("strict", [ok, ok, dict(ok, verdict="CHECK")]),
                (
                    "contrast",
                    [
                        dict(ok, back_translation="bank"),
                        dict(ok, back_translation="shore", verdict="SENSE"),
                    ],
                ),
            ]:
                p = self.stage(stage)
                self.assertFalse(worker.process(self.db, p.parent))
                submit.assert_called_once_with(p, True)
                submit.reset_mock()
                (p / "batch.id").write_text("mock")
                key = e.json.loads((p / "requests.jsonl").read_text())["custom_id"]
                body = dict(
                    status="completed",
                    output=[
                        dict(
                            content=[
                                dict(
                                    type="output_text",
                                    text=e.compact(dict(enumerate(values))),
                                )
                            ]
                        )
                    ],
                )
                result.update(custom_id=key, response=dict(status_code=200, body=body))
                self.assertTrue(worker.process(self.db, p.parent))
                self.assertTrue(worker.process(self.db, p.parent))
                submit.assert_not_called()
            v.complete(self.db)
