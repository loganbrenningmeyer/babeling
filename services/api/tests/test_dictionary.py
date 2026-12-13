import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routes import dictionary, reader_dictionary


class DictionaryExplorerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name)
        self.path = work / "reader.sqlite"
        self.output = work / "lexicon-v3-final" / "definitions.sqlite"
        self.output.parent.mkdir()
        self.enterContext(patch.object(dictionary, "WORK", work))
        self.enterContext(patch.object(dictionary.define, "DB_PATH", self.path))
        self.make_dictionary(self.path, False)
        app = FastAPI()
        app.include_router(dictionary.router)
        self.client = TestClient(app)

    def make_dictionary(self, path, multilingual):
        db = sqlite3.connect(path)
        db.executescript("""
            PRAGMA user_version=3;
            CREATE TABLE dict_forms(lang, form, lemma);
            INSERT INTO dict_forms VALUES ('fr', 'conseils', 'conseil');
            CREATE TABLE dict_form_entries(lang, form, lemma, pos, ipa);
            INSERT INTO dict_form_entries VALUES ('fr', 'conseils', 'conseil', 'noun', 'kɔ̃.sɛj');
            CREATE TABLE dict_entries(lang, lemma, pos, gloss_lang, ipa, senses_json, spelling, source_id INTEGER PRIMARY KEY);
        """)
        def insert(lemma, edition, *glosses):
            db.execute("INSERT INTO dict_entries VALUES ('fr', ?, 'noun', ?, NULL, ?, ?, NULL)",
                       (lemma, edition, json.dumps([dict(ordinal=i, gloss=g, examples=[], tags=[]) for i,g in enumerate(glosses)]), lemma))
        insert("conseil", "de", "Rat")
        if multilingual:
            insert("conseil", "en", "advice", "council")
        for i in range(21):
            insert(f"é{i:02}", "en", "example")
        insert("é00", "de", "Beispiel")
        insert("é%", "en", *map(str, range(12)))
        db.commit()
        db.close()

    def test_reader_preview_is_authenticated_without_inspector(self):
        app = FastAPI()
        app.include_router(reader_dictionary.router)
        client = TestClient(app)
        url = "/reader-dictionary?lang=fr&reference=de"
        pane = {"words": ["conseils"], "spaces": [""]}
        page = {"study": pane, "translation": pane, "links": {}, "groups": {}}
        self.assertEqual(client.post(url, json=page).status_code, 401)
        app.dependency_overrides[reader_dictionary.get_current_clerk_user_id] = lambda: "test"
        with patch.object(reader_dictionary.preview_ranking, "_pipeline", return_value=None):
            self.assertEqual(client.post(url, json=page).status_code, 200)
        self.assertEqual(client.get("/dictionary/sources").status_code, 404)

    def test_page_preview(self):
        url = "/dictionary/reader-preview?lang=fr&reference=de"
        page = dict(study=dict(words=["conseils", "unknown", "conseils"], spaces=[" ", " ", ""]),
                    translation=dict(words=["Rat"], spaces=[""]), links={0: [0]}, groups={0: "conseils unknown"})
        with patch.object(reader_dictionary.preview_ranking, "_pipeline", return_value=None):
            data = self.client.post(url, json=page).json()
        self.assertEqual(data["words"]["0"], data["words"]["2"])
        self.assertIsNone(data["words"]["1"])
        self.assertIsNone(data["groups"]["0"])
        meaning = data["words"]["0"]["meanings"][0]
        self.assertEqual(meaning["lemma"], "conseil")
        self.assertEqual(meaning["gloss"], "Rat")
        from babeling_nlp.annotation import sense_key
        with dictionary.connect(self.path) as db:
            candidates = dictionary.define.lookup_candidates(db.cursor(), "conseils", "fr")
        selected = {"lemma": "conseil", "pos_lemma": "noun", "sense_id": candidates[0]["senses"][0]["id"]}
        self.assertEqual(meaning["id"], sense_key(selected, candidates, "fr"))
        for invalid in [dict(links={0: [-1]}), dict(groups={0: "x" * 513}),
                        dict(study=dict(words=["conseils"], spaces=[]))]:
            self.assertEqual(self.client.post(url, json=page | invalid).status_code, 422)

    def test_sources_and_form(self):
        self.output.with_suffix(".sqlite.partial").touch()
        self.assertFalse(self.client.get("/dictionary/sources").json()["improved"])
        self.assertEqual(self.client.get("/dictionary?source=improved").status_code, 503)
        self.make_dictionary(self.output, True)
        self.assertTrue(self.client.get("/dictionary/sources").json()["improved"])
        item = self.client.get("/dictionary?word=Conseils&source=improved").json()["lookups"][0]
        self.assertEqual(item["forms"][0]["ipa"], "kɔ̃.sɛj")
        self.assertEqual([e["edition"] for e in item["entries"]], ["en", "de"])
        self.assertEqual(item["preview"]["gloss"], "")
        original = self.client.get("/dictionary?word=conseils&reference=de").json()["lookups"][0]
        self.assertEqual(original["preview"]["gloss"], "")

    def test_pages_and_prefix(self):
        data = self.client.get("/dictionary?prefix=É&view=page").json()
        self.assertTrue(data["more"])
        self.assertEqual(len(data["lookups"]), 20)
        self.assertEqual(data["words"][:2], ["é%", "é00"])
        first = data["lookups"][0]
        self.assertEqual(len(first["entries"][0]["senses"]), 12)
        self.assertEqual(len(first["candidates"][0]["senses"]), 10)
        self.assertEqual(self.client.get("/dictionary?prefix=é&page=2").json()["words"], ["é19", "é20"])
        self.assertEqual(self.client.get("/dictionary?prefix=é%25").json()["words"], ["é%"])
        self.assertEqual(self.client.get("/dictionary?word=zzz").json()["lookups"][0]["entries"], [])
        self.assertEqual(self.client.get("/dictionary?page=0").status_code, 422)
