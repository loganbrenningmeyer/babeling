import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException
from api.routes.annotate import selection, selection_form
from api.services import vocabulary
from babeling_nlp.annotation import sense_key
from babeling_nlp.learning_target import concise_gloss, learning_target, verb_focus


class VocabularyTest(unittest.TestCase):
    @patch("babeling_nlp.learning_target._forms")
    def test_learning_target(self, forms):
        forms.side_effect = lambda _, lang, word: {
            "ai": [("avoir", "verb", "e")], "savez": [("savoir", "verb", "save")],
        }.get(word, [])
        self.assertEqual(verb_focus(["J’", "ai"], "fr"), 1)
        self.assertEqual(verb_focus(["ne", "savez"], "fr"), 1)
        self.assertIsNone(verb_focus(["ne", "pas"], "fr"))
        self.assertIsNone(verb_focus(["quelque", "chose"], "fr"))
        self.assertEqual(learning_target(["ne", "savez"], "fr", "savoir", "verb"), (1, "/save/"))
        self.assertIsNone(learning_target(["ne", "savez"], "fr", "avoir", "verb", "savez"))
        self.assertIsNone(learning_target(["ai", "ai"], "fr", "avoir", "verb", "ai"))
        self.assertIsNone(learning_target(["ne", "pas"], "fr", "ne … pas", "adv", "pas"))
        self.assertIsNone(learning_target(["J’", "ai"], "fr", "avoir", "verb", ""))

    def test_verified_gloss_uses_reference_language(self):
        data = dict(lemma="savoir", pos_lemma="verb", sense_id="en:7:0", gloss="to know something")
        entry = dict(lemma="savoir", pos="verb", gloss_lang="en", senses=[dict(id="en:7:0", gloss="to know")])
        data["sense_key"] = sense_key(data, [entry], "fr")
        self.assertEqual(concise_gloss(data, [entry], "fr", "en"), "to know")
        self.assertEqual(concise_gloss(data, [entry], "fr", "de"), data["gloss"])
        entry["senses"][0]["gloss"] = "a different sense"
        self.assertEqual(concise_gloss(data, [entry], "fr", "en"), data["gloss"])

    def test_joined_and_discontinuous(self):
        target = SimpleNamespace(words=["J’", "ai", "dit", "non"], spaces=["", " ", " ", ""],
                                 sent_ids=[0, 0, 0, 0])
        req = SimpleNamespace(tgt=target, selection_ids=[1, 0], tgt_idx=1, tgt_to_src={0: [2], 1: [2]})
        self.assertEqual(selection_form(target, selection(req)), "J’ai")
        req.tgt_idx = 0
        self.assertEqual(selection_form(target, selection(req)), "J’ai")
        target.words = ["ne", "sais", "pas"]
        self.assertEqual(selection_form(target, [0, 2]), "ne … pas")
        req.tgt_to_src[1] = [3]
        with self.assertRaises(HTTPException):
            selection(req)

    def test_sense_requires_matching_candidate_and_content(self):
        data = dict(lemma="voler", pos_lemma="verb", sense_id="en:42:1")
        candidate = dict(lemma="voler", pos="verb", senses=[dict(id="en:42:1", gloss="fly")])
        original = sense_key(data, [candidate], "fr")
        self.assertTrue(original.startswith("v3:en:42:1:"))
        self.assertIsNone(sense_key({**data, "lemma": "vol"}, [candidate], "fr"))
        self.assertIsNone(sense_key({**data, "sense_id": "invalid"}, [candidate], "fr"))
        candidate["senses"][0]["gloss"] = "steal"
        self.assertNotEqual(original, sense_key(data, [candidate], "fr"))

    @patch.object(vocabulary, "classify")
    @patch.object(vocabulary, "peers")
    def test_match_fallback_and_outage(self, peers, classify):
        row = SimpleNamespace(user_id=1, form="vole", sense_key="fr:1", gloss="fly",
                              tgt_sentence="Il vole.", explanation="flight")
        old = SimpleNamespace(**vars(row), meaning_id="one")
        peers.return_value = [old]
        db = Mock()
        self.assertEqual(vocabulary.resolve_and_lock(db, row), "one")
        classify.assert_not_called()
        row.sense_key = "en:2"
        classify.return_value = "one"
        self.assertEqual(vocabulary.resolve_and_lock(db, row), "one")
        classify.assert_called_once()
        classify.return_value = None
        self.assertNotEqual(vocabulary.resolve_and_lock(db, row), "one")
        classify.side_effect = TimeoutError()
        with self.assertLogs(vocabulary.__name__, level="WARNING"):
            self.assertNotEqual(vocabulary.resolve_and_lock(db, row), "one")
        self.assertIsNone(row.sense_key)

    @patch.object(vocabulary, "classify")
    @patch.object(vocabulary, "peers")
    def test_recheck_after_concurrent_first_save(self, peers, classify):
        row = SimpleNamespace(user_id=1, sense_key="verified")
        peers.side_effect = [[], [SimpleNamespace(meaning_id="concurrent", sense_key="verified")]]
        self.assertEqual(vocabulary.resolve_and_lock(Mock(), row), "concurrent")
        classify.assert_not_called()
