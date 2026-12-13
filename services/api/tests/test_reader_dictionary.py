import json
import sqlite3
import unittest
from types import SimpleNamespace

from babeling_nlp import define, luna_annotation
from babeling_nlp.annotation import reader_card


class ReaderDictionaryTest(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.cur = db.cursor()
        db.executescript("""
            PRAGMA user_version=3;
            CREATE TABLE dict_form_entries(lang,form,lemma,pos,ipa);
            CREATE VIEW dict_forms AS SELECT DISTINCT lang,form,lemma FROM dict_form_entries;
            CREATE TABLE dict_entries(lang,lemma,pos,gloss_lang,source_id,spelling,ipa,senses_json);
            INSERT INTO dict_form_entries VALUES
                ('fr','ai','avoir','verb','e'),('fr','suis','être','verb','sɥi'),
                ('fr','suis','suivre','verb','sɥi'),('en','leads','lead','noun','lɛdz');
        """)
        self.add("fr", "avoir", "verb", "en", 1, "a.vwaʁ", "have")
        self.add("fr", "avoir", "noun", "en", 2, None, "asset")
        self.add("fr", "avoir", "verb", "de", 3, None, "haben")
        self.add("fr", "être", "verb", "en", 4, None, "be")
        self.add("fr", "suivre", "verb", "en", 5, None, "follow")
        self.add("en", "lead", "noun", "en", 6, "lɛd", "metal")
        self.add("en", "lead", "noun", "en", 7, "liːd", "guidance")
        self.add("en", "lead", "noun", "es", 8, "lɛd", "guía")
        self.add("en", "Lead", "name", "en", 9, None, "city")
        self.add("en", "lead", "noun", "en", 10, "lɛd", "metal")
        self.add("en", "read", "verb", "en", 11, "riːd", "interpret")

    def add(self, lang, lemma, pos, edition, uid, ipa, gloss):
        self.cur.execute(
            "INSERT INTO dict_entries VALUES (?,?,?,?,?,?,?,?)",
            (
                lang,
                lemma.lower(),
                pos,
                edition,
                uid,
                lemma,
                ipa,
                json.dumps([{"ordinal": 3, "gloss": gloss}]),
            ),
        )

    def test_legacy_dictionary_is_rejected_before_lookup(self):
        self.cur.execute("PRAGMA user_version=0")
        with self.assertRaisesRegex(ValueError, "V3 dictionary"):
            define.lookup_candidates(self.cur, "ai", "fr")

    def test_forms_keep_supported_alternatives_and_reference_order(self):
        ai = define.lookup_candidates(self.cur, "ai", "fr")
        self.assertEqual(
            [c["gloss_lang"] for c in define.model_candidates(ai, "en")], ["en", "de"]
        )
        self.assertEqual({c["pos"] for c in ai}, {"verb"})
        self.assertEqual(define.dictionary_preview(ai[:1], "en")["gloss"], "")
        self.assertEqual(
            {c["pos"] for c in define.lookup_candidates(self.cur, "avoir", "fr")},
            {"noun", "verb"},
        )
        self.assertEqual(
            {c["lemma"] for c in define.lookup_candidates(self.cur, "Suis", "fr")},
            {"être", "suivre"},
        )
        data = {
            "sense_id": "en:1:3",
            "lemma": "avoir",
            "pos_lemma": "verb",
            "pos_form": "verb",
            "ipa_lemma": "/model/",
            "ipa_form": "/model/",
        }
        result = reader_card(data, "ai", "fr", ai)["definition"]
        self.assertEqual((result["ipa_form"], result["ipa_lemma"]), ("/e/", "/a.vwaʁ/"))

    def test_homographs_round_trip_and_untrusted_ids(self):
        candidates = define.lookup_candidates(self.cur, "lead", "en")
        self.assertEqual(len(candidates), 3)
        self.assertIn(
            "Lead",
            {c["lemma"] for c in define.lookup_candidates(self.cur, "Lead", "en")},
        )
        body = luna_annotation.request_body("", "es", "en", candidates, "", "")
        self.assertIn('"headword_ipa": "liːd"', body["input"])
        self.assertNotIn("form_ipa", body["input"])
        self.assertNotIn(
            "enum", body["text"]["format"]["schema"]["properties"]["pos_lemma"]
        )
        for uid, expected in [
            ("en:6:3", "/lɛd/"),
            ("en:7:3", "/liːd/"),
            ("es:8:3", "/model/"),
            ("en:7:0", "/model/"),
            ("", "/model/"),
        ]:
            data = {
                "sense_id": uid,
                "lemma": "lead",
                "pos_lemma": "noun",
                "pos_form": "noun",
                "ipa_lemma": "/model/",
                "ipa_form": "/model/",
                "gloss": "test",
                "explanation": "test",
                "examples": [{"es": "test", "en": "test"}] * 2,
            }
            response = SimpleNamespace(status="completed", output_text=json.dumps(data))
            card = luna_annotation.decode_card(
                response, "es", "en", "lead", "en", candidates
            )
            self.assertEqual(card["definition"]["ipa_form"], expected)
            self.assertNotIn("sense_id", card["definition"])

    def test_contextual_form_survives_ambiguous_or_identical_spelling(self):
        for word, lemma, pos, uid, form in [
            ("leads", "lead", "noun", "en:7:3", "/liːdz/"),
            ("read", "read", "verb", "en:11:3", "/rɛd/"),
        ]:
            data = {
                "sense_id": uid,
                "lemma": lemma,
                "pos_lemma": pos,
                "pos_form": pos,
                "ipa_lemma": "/model/",
                "ipa_form": form,
            }
            candidates = define.lookup_candidates(self.cur, word, "en")
            self.assertEqual(
                reader_card(data, word, "en", candidates)["definition"]["ipa_form"],
                form,
            )
