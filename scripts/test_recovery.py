from scripts import test_enrich_run as fixtures
from scripts.lexicon import recovery as r
from scripts.lexicon import enrich as e
import sqlite3
import unittest


class Recovery(unittest.TestCase):
    setUp = fixtures.Hybrid.setUp
    stage = fixtures.Hybrid.stage
    replay = fixtures.Hybrid.replay

    def test_cycle(self):
        source = self.root
        first = self.db
        self.replay(self.stage("draft"), ["銀行", "岸", "土手", "", "bad"])
        ok = dict(meaning="bank", verdict="OK")
        self.replay(
            self.stage("strict"),
            [ok, dict(ok, verdict="SENSE"), dict(ok, verdict="UNSUPPORTED")],
        )
        self.replay(self.stage("contrast"), [dict(ok, back_translation="bank")])
        self.root = source.parent / "retry"
        r.prepare(source, self.root)
        self.db = sqlite3.connect(self.root / "run.sqlite")
        self.addCleanup(self.db.close)
        db = self.db
        self.assertEqual(db.execute("select expected from run_config").fetchone(), (3,))
        self.assertEqual(
            db.execute("select count(*) from manual_review").fetchone(), (1,)
        )
        draft = self.root / "draft/0000"
        body = e.json.loads((draft / "requests.jsonl").read_text())["body"]
        self.assertIn("SENSE", body["input"])
        result = ["岸", "銀行業", "堤防"]
        self.replay(draft, result)
        self.replay(draft, result)
        self.assertEqual(
            db.execute(
                "select count(*) from draft where verdict='held: unchanged'"
            ).fetchone(),
            (1,),
        )
        self.replay(self.stage("strict"), [ok, ok])
        with self.assertRaises(ValueError):
            r.merge(source, self.root, source.parent / "early")
        self.replay(
            self.stage("contrast"),
            [
                dict(ok, back_translation="banking"),
                dict(ok, verdict="FORM", back_translation="dike"),
            ],
        )
        output = source.parent / "merged.sqlite"
        r.merge(source, self.root, output)
        with e.readonly(output) as merged:
            self.assertEqual(
                merged.execute(
                    "select gloss from draft where verdict='accepted' order by id"
                ).fetchall(),
                [("銀行",), ("銀行業",)],
            )
            self.assertEqual(
                merged.execute("select count(*) from original_audit").fetchone(), (1,)
            )
            e.publish(merged, self.base, source.parent / "built")
        merged.close()
        self.assertEqual(
            first.execute(
                "select count(*) from draft where verdict='accepted'"
            ).fetchone(),
            (1,),
        )
        with self.assertRaises(ValueError):
            r.merge(source, self.root, output)
        first.execute("UPDATE seed SET spelling='changed'")
        first.commit()
        with self.assertRaises(ValueError):
            r.merge(source, self.root, source.parent / "stale")
        with self.assertRaises(ValueError):
            r.prepare(self.root, source.parent / "again")

    def test_preview(self):
        self.replay(self.stage("draft"), ["銀行", "岸", "土手", "", "wrong"])
        preview = self.root.parent / "preview"
        r.prepare(self.root, preview, True)
        self.assertFalse((preview / "ready").exists())
        with self.assertRaises(ValueError):
            r.prepare(self.root, self.root.parent / "live")
        with self.assertRaises(ValueError):
            r.merge(self.root, preview, self.root.parent / "merged")

    def test_formatting_and_manual(self):
        self.replay(
            self.stage("draft"), [" 銀行 ", " 岸 ", " 土手 ", " 銀行業 ", " 堤防 "]
        )
        root = self.root.parent / "local"
        r.prepare(self.root, root)
        self.assertFalse((root / "draft").exists())
        with e.readonly(root / "run.sqlite") as db:
            self.assertEqual(
                db.execute(
                    "select count(*) from draft where verdict is null"
                ).fetchone(),
                (5,),
            )
            with self.assertRaises(ValueError):
                e.publish(db, self.base, root / "out")
        db.close()
        self.assertEqual(r.route("held: strict CHECK"), "manual")
        self.assertEqual(r.route("held: contrast SENSE"), "correct")
        self.assertEqual(r.route("held: copied evidence"), "translate")
        self.assertEqual(r.route("held: unexplained name"), "identify")
