import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import wiktionary
from babeling_nlp import define


class DictionaryTest(unittest.TestCase):
    def test_editions_and_etymologies(self):
        with tempfile.TemporaryDirectory() as folder:
            for order in (("de", "en"), ("en", "de")):
                path = Path(folder) / order[0]
                wiktionary.init_db(path)
                entry = dict(lang_code="fr", word="conseil", pos="noun", forms=[{"form": "conseils"}])
                db = sqlite3.connect(path)
                for lang in order:
                    for gloss in (["advice", "council", "advice"] if lang == "en" else ["Rat"]):
                        wiktionary.store_def(
                            dict(entry, senses=[{"glosses": [gloss]}],
                                 sounds=[{"ipa": "/kɔ̃.sɛj/"}] if gloss == "council" else []),
                            db.cursor(), lang,
                        )
                db.commit()
                db.close()
                with self.assertRaises(FileExistsError):
                    wiktionary.init_db(path)
                # Check the raw import directly. Only compiled snapshots can be
                # opened in the reader.
                with sqlite3.connect(path) as db:
                    rows = db.execute(
                        "SELECT gloss_lang, senses_json, ipa FROM dict_entries "
                        "WHERE lang='fr' AND lemma='conseil' AND pos='noun'"
                    ).fetchall()
                    self.assertEqual({lang: [s["gloss"] for s in json.loads(raw)]
                                      for lang, raw, _ in rows},
                                     {"en": ["advice", "council"], "de": ["Rat"]})
                    self.assertIn("kɔ̃.sɛj", [ipa for _, _, ipa in rows])
                    self.assertEqual(db.execute(
                        "SELECT lemma FROM dict_forms WHERE form='conseils'"
                    ).fetchall(), [("conseil",)])
                db.close()
                with patch.object(define, "DB_PATH", path), self.assertRaisesRegex(ValueError, "V3"):
                    define.get_definition_candidates("conseils", "fr")
