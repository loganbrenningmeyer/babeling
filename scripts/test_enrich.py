import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.lexicon import enrich as e


class Enrichment(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.base = self.root / "base.sqlite"
        db = sqlite3.connect(self.base)
        db.executescript("""PRAGMA user_version=3;
            CREATE TABLE dict_entries(lang,lemma,pos,gloss_lang,source_id,spelling,ipa,senses_json);
            CREATE TABLE ar_reading(form); INSERT INTO ar_reading VALUES('ذهب');""")
        for edition, glosses in [("en", ["eye", "snow", "sprout"]), ("es", ["ojo"])]:
            senses = [dict(ordinal=i, gloss=text) for i, text in enumerate(glosses)]
            db.execute("INSERT INTO dict_entries VALUES('ko','눈','noun',?,1,'눈',NULL,?)",
                       (edition, json.dumps(senses)))
        db.commit()
        db.close()
        self.digest = e.checksum(self.base)
        path = self.root / "plan.sqlite"
        e.plan(self.base, path)
        self.db = sqlite3.connect(path)
        self.addCleanup(self.db.close)

    def replay(self, folder, result):
        job = json.loads((folder / "requests.jsonl").read_text())
        response = dict(custom_id=job["custom_id"], response=dict(status_code=200,
            body=dict(status="completed", output=[dict(content=[dict(type="output_text",
                text=e.compact(result))])], usage=dict(input_tokens=99, output_tokens=20))))
        output = folder / "results.jsonl"
        output.write_text(e.compact(response))
        e.ingest(self.db, folder, output)

    def test_review_and_fresh_build(self):
        self.assertEqual(list(e.tasks(self.db, "ko", "es", False, 0)), [])
        folder = self.root / "draft"
        e.export(self.db, folder, ["ko"], ["ar"])
        result = {"0": "عين", "1": "ثلج", "2": "not Arabic"}
        self.replay(folder, result)
        self.replay(folder, result)
        self.assertEqual(self.db.execute("SELECT count(*) FROM receipt").fetchone(), (1,))
        review = self.root / "review"
        e.export(self.db, review, ["ko"], ["ar"], verify=True)
        with self.assertRaises(ValueError):
            self.replay(review, {"0": True, "1": "true"})
        self.replay(review, {"0": True, "1": False})
        candidate = self.root / "next.sqlite"
        e.publish(self.db, self.base, candidate)
        self.assertEqual(e.checksum(self.base), self.digest)
        db = sqlite3.connect(candidate)
        self.addCleanup(db.close)
        rows = list(db.execute("SELECT senses_json FROM dict_entries WHERE gloss_lang='ar'"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(json.loads(rows[0][0])[0]["gloss"], "عين")
        self.assertEqual(db.execute("SELECT * FROM ar_reading").fetchone(), ("ذهب",))
        self.assertEqual(db.execute("SELECT edition,entry,ordinal FROM enrichment").fetchone(), ("en",1,0))
        with self.assertRaises(ValueError):
            e.publish(self.db, self.base, candidate)

    def test_standard_resume(self):
        from unittest.mock import patch
        folder = self.root / "standard"
        e.export(self.db, folder, ["ko"], ["ar"])
        with patch("babeling_nlp.luna_translation.client") as client:
            create = client.return_value.responses.create
            create.return_value.model_dump.return_value = dict(
                status="completed", output=[dict(content=[dict(type="output_text",
                    text=e.compact({"0":"عين","1":"ثلج","2":""}))])],
                usage=dict(input_tokens=90, output_tokens=12))
            e.standard(folder)
            e.standard(folder)
            create.assert_called_once()
            e.ingest(self.db, folder, folder / "results.jsonl")
            self.assertEqual(self.db.execute("SELECT count(*) FROM draft").fetchone(), (3,))
            with self.assertRaises(ValueError):
                e.remote(folder, True)

    def test_reject_wrong_response_keys(self):
        folder = self.root / "draft"
        e.export(self.db, folder, ["ko"], ["ar"])
        with self.assertRaises(ValueError):
            self.replay(folder, {"2": "ثلج"})
        self.assertEqual(self.db.execute("SELECT count(*) FROM draft").fetchone(), (0,))


class CatalogMatching(unittest.TestCase):
    def test_spelling_and_part_of_speech(self):
        counts = e.Counter()
        e.add_word(counts, "en", "be", "AUX", 700)
        self.assertEqual(counts["be", "verb"], 700)
        for key in [("BE", "abbrev"), ("BE", "noun"), ("be", "noun")]:
            self.assertEqual(counts[key], 0)
        e.add_word(counts, "de", "Buch", "NOUN")
        self.assertEqual(counts["Buch", "noun"], 1)
        e.add_word(counts, "en", "May", "PROPN")
        self.assertEqual(counts["may", "verb"], 0)

    def test_distinct_books(self):
        import gzip
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for file, data in [
                ("en.json.gz", {"a": {"went": 50, "gone": 1, "books": 12}, "b": {"books": 2}}),
                ("en.tags.gz", {"went": ["go","VERB"], "gone": ["go","VERB"], "books": ["book","NOUN"]})
            ]:
                with gzip.open(root/file, "wt") as f:
                    json.dump(data, f)
            freq, spread = e.catalog_counts(root, "en")
            self.assertEqual(freq["go", "verb"], 51)
            self.assertEqual(spread["go", "verb"], 1)
            self.assertEqual(spread["book", "noun"], 2)

    def test_scope_respects_uncommon_and_spread(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE seed(spelling, pud, books, uncommon);
            INSERT INTO seed VALUES ('one',0,1,0), ('two',0,2,0),
              ('corpus',1,0,0), ('obsolete',1,5,1);
        """)
        rows = db.execute("SELECT spelling FROM seed s WHERE " + e.SCOPES["focused"])
        self.assertEqual(sorted(x for x, in rows), ["corpus", "two"])

    def test_review_hold(self):
        self.assertTrue(e.review_hold("es","el","det","bestimmter Artikel Nominativ Singular","الرفع"))
        self.assertTrue(e.review_hold("es","emocioné","verb","Première personne du singulier du prétérit","I moved"))
        self.assertTrue(e.review_hold("fr","Saint-Père","name","Commune française","Saint-Père"))
        self.assertIsNone(e.review_hold("de","der","article","Nominativ Singular","the"))
