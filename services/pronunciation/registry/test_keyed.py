import sqlite3
import tempfile
import unittest
from pathlib import Path

import process_keyed as worker
from mfa_keyed_remote import extract


class KeyedAlignment(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            create table file(id,name);
            create table sound_file(file_id,duration);
            create table utterance(id,file_id,speaker_id,text);
            create table speaker(id,name);
            create table word_interval(id,utterance_id,word_id,begin,end,duration);
            create table word(id,word,word_type);
            create table phone_interval(utterance_id,phone_id,duration);
            create table phone(id,phone_type);
            insert into file values(1,'first'),(2,'missing'),(3,'last');
            insert into sound_file values(1,2),(2,2),(3,2);
            insert into utterance values(42,1,1,'same'),(15,2,1,'lost'),(7,3,2,'same');
            insert into speaker values(1,'one'),(2,'two');
            insert into word values(1,'same','speech'),(2,'lost','speech'),(3,'sil','silence');
            insert into word_interval values(1,7,1,0.65,1.1,0.45),(2,42,1,0.2,0.5,0.3),
                (3,15,2,0,0.2,0.2),(4,7,3,0,0.65,0.65);
            insert into phone values(1,'non_silence'),(2,'silence');
            insert into phone_interval values(7,1,0.2),(42,1,0.1),(15,2,0.2);
        """)
        self.items = {
            "first": ["one", "same"],
            "missing": ["one", "lost"],
            "last": ["two", "same"],
        }

    def test_stays_with_file_even_when_label_is_repeated(self):
        self.assertEqual(
            extract(self.db, self.items),
            {
                "first": [[0.2, 0.5, "same"]],
                "missing": [],
                "last": [[0.65, 1.1, "same"]],
            },
        )

    def test_local_quarantine(self):
        for statement in [
            "update speaker set name='drift' where id=1",
            "update utterance set text='drift' where id=42",
            "delete from utterance where id=42",
            "update word_interval set end=3 where utterance_id=42",
            "insert into utterance values(99,1,1,'same')",
        ]:
            with self.subTest(statement=statement):
                self.db.execute(statement)
                out = extract(self.db, self.items)
                self.assertEqual(out["first"], [])
                self.assertEqual(out["last"], [[0.65, 1.1, "same"]])
                self.db.rollback()

    def test_caches_and_transcript_checks(self):
        self.assertNotEqual(worker.ROOT, worker.renderer.OUT)
        with tempfile.TemporaryDirectory() as tmp:
            provider = worker.KeyedProvider(Path(tmp), {})
            self.addCleanup(provider.db.close)
            for locale in worker.MODELS:
                with self.subTest(locale=locale):
                    self.assertNotEqual(
                        provider.key("sha", locale, "same"),
                        worker.Provider.key("sha", locale, "same"),
                    )
                    provider.save("sha", locale, "same", [[0, 1, "other"]], "test")
                    self.assertIsNone(provider.get("sha", locale, "same")[0])
