import json
import sqlite3
import unittest

from babeling_nlp.arabic_pronunciation import compatible, resolve


class ArabicPronunciationTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute(
            "create table dict_evidence(id,edition,spelling,pos,sounds,forms)"
        )
        for key, stem, pos, form, ipa in [
            (1, "ذهب", "verb", "ذَهَبَ", "ða.ha.ba"),
            (2, "ذهب", "noun", "ذَهَب", "ða.hab"),
            (3, "كتاب", "noun", "كِتَاب", "ki.taːb"),
        ]:
            forms = [{"form": form, "tags": ["canonical"]}]
            if key == 3:
                forms.extend([{"form": "كُتُب"}, {"form": "كُتُبٌ"}])
            self.db.execute(
                "insert into dict_evidence values (?,'en',?,?,?,?)",
                (
                    key,
                    stem,
                    pos,
                    json.dumps([{"ipa": "/" + ipa + "/"}]),
                    json.dumps(forms),
                ),
            )

    def card(self, key, visible=1):
        return {
            "visible": visible,
            "meanings": [
                {
                    "id": f"v3:en:{key}:0:hash",
                    "pos": "verb" if key == 1 else "noun",
                    "lemma": "كتاب" if key == 3 else "ذهب",
                }
            ],
        }

    def test_meaning_controls_ipa(self):
        self.assertEqual(resolve(self.db, "ذهب", self.card(1))["ipa"], "ða.ha.ba")
        self.assertEqual(resolve(self.db, "ذهب", self.card(2))["ipa"], "ða.hab")
        self.assertIsNone(resolve(self.db, "ذهب", self.card(1, 2)))

    def test_never_substitute_lemma(self):
        plural = resolve(self.db, "كتب", self.card(3))
        self.assertEqual(plural["vocalized"], "كُتُب")
        self.assertIsNone(plural["ipa"])
        self.assertIsNone(resolve(self.db, "كتابها", self.card(3)))

    def test_written_marks_constrain_candidates(self):
        self.assertTrue(compatible("كتُب", "كُتُب"))
        self.assertFalse(compatible("كُتب", "كَتَبَ"))
        self.assertFalse(compatible("علّم", "عَلَم"))
        self.assertIsNone(resolve(self.db, "ذَهَّبَ", self.card(1)))
