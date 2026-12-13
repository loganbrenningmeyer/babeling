import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from babeling_nlp import define
from api.routes.reader_dictionary import PreviewPage, reader_preview


class ReaderReferenceTest(unittest.TestCase):
    @patch("api.routes.reader_dictionary.preview_ranking.tag", return_value=[("VERB", "redéplier")])
    def test_previews_only_use_requested_reference(self, tag):
        page = PreviewPage(
            study=dict(words=["redéplier"], spaces=[""]),
            translation=dict(words=["unfold"], spaces=[""]),
            links={}, groups={0: "redéplier"},
        )
        with TemporaryDirectory() as folder:
            path = Path(folder) / "definitions.sqlite"
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    PRAGMA user_version=3;
                    CREATE TABLE dict_form_entries(lang,form,lemma,pos,ipa);
                    CREATE VIEW dict_forms AS SELECT DISTINCT lang,form,lemma FROM dict_form_entries;
                    CREATE TABLE dict_entries(lang,lemma,pos,gloss_lang,source_id,spelling,ipa,senses_json);
                """)
                for uid, lang, gloss in [(1, "fr", "Déplier à nouveau."), (2, "it", "Riaprire.")]:
                    db.execute("INSERT INTO dict_entries VALUES ('fr','redéplier','verb',?,?,'redéplier',NULL,?)",
                               (lang, uid, json.dumps([{"ordinal": 0, "gloss": gloss}])))
                db.commit()
            with patch.object(define, "DB_PATH", path):
                for ref in ("en", "de"):
                    result = reader_preview(page, "fr", ref)
                    self.assertEqual(result, {"words": {0: None}, "groups": {0: None}})
                for ref in ("it", "fr"):
                    for group in reader_preview(page, "fr", ref).values():
                        self.assertEqual([m["gloss_lang"] for m in group[0]["meanings"]], [ref])

    def test_french_clitic_spellings(self):
        for token in ("-je", "-vous", "-nous", "-lui", "-ils"):
            self.assertEqual(define.reader_word(token, "fr"), token[1:])
        for token in ("pensez-vous", "peut-être", "-ment", "m’", "savoir-faire"):
            self.assertEqual(define.reader_word(token, "fr"), token)
        self.assertEqual(define.reader_word("-je", "de"), "-je")
