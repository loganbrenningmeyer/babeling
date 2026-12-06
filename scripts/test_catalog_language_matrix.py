import itertools
import unittest
from unittest.mock import patch

from test_catalog_translation_validation import edition
from repair_catalog import source_request
from api.config import LANGS
from catalog_punctuation import punctuation_patch
from catalog_quotation_scope import inner_pairs, mapped_span_patch, QUOTES
from catalog_translation_validation import NEGATIVE_REPLY, review_duplicate_pairs, context_candidates


class CatalogLanguageMatrixTest(unittest.TestCase):
    def test_all_supported_directions(self):
        role = {"en": "another bad driver", "es": "otra mala conductora", "fr": "une autre conductrice",
                "de": "ein anderer Fahrer", "it": "un altro conducente"}
        for src, tgt in itertools.permutations(LANGS, 2):
            with self.subTest(src=src, tgt=tgt):
                req = source_request(edition([NEGATIVE_REPLY[src]+".", NEGATIVE_REPLY[src]+"?"]))
                ans = edition([NEGATIVE_REPLY[tgt]+".", NEGATIVE_REPLY[tgt]+"?"])
                with patch("catalog_translation_validation.request_review") as api:
                    self.assertFalse(review_duplicate_pairs(req, ans, src, tgt))
                    api.assert_not_called()
                self.assertEqual(context_candidates(source_request(edition([role[src]])),
                                                    edition([role[tgt]]), src, tgt), {0})
                self.assertEqual(punctuation_patch(["[ A.", "]"], ["[ B.]", "]"], tgt), {0: "[ B."})
                self.assertFalse(punctuation_patch(["[ A.]", "B."], ["[ B.]", "A."], tgt))
                self.assertEqual(punctuation_patch(["Test?"], ["Test?"], tgt),
                                 {0: "¿Test?"} if tgt == "es" else {})
                so = QUOTES[src][0]
                si = inner_pairs(src, so)[0]
                to = QUOTES[tgt][0]
                ti = inner_pairs(tgt, to)[0]
                source = [so[0]+si[0]+"A.", "B."+si[1], "C."+so[1]]
                faulty = [to[0]+"A.", "B."+to[1], "C."+to[1]]
                expected = {0: to[0]+(" " if tgt == "fr" else "")+ti[0]+"A.", 1: "B."+ti[1]}
                self.assertEqual(mapped_span_patch(source, faulty, src, tgt), expected)
                self.assertFalse(mapped_span_patch(source, [expected[0], expected[1], faulty[2]], src, tgt))
                self.assertFalse(mapped_span_patch(source, faulty[:2]+["C."], src, tgt))

    def test_inverted_question_can_span_several_slots(self):
        text = ["¿Quién", "de todos", "Vendrá?"]
        self.assertFalse(punctuation_patch(["Who", "of them", "Will come?"], text, "es"))

    def test_literal_neighbor_excerpt_cannot_unlock_a_correct_neighbor(self):
        from catalog_translation_validation import review_duplicate_pairs
        req = source_request(edition(["Where?", "A key fell.", "Silence."]))
        target = edition(["¿Dónde?", "Silencio.", "Silencio."])
        verdict = {"p1s2": {"action": "repair", "evidence": "The falling key is missing."},
                   "p1s3": {"action": "keep", "evidence": "Silence is correct."},
                   "spill": [{"key": "p1s1", "origin": "p1s2", "source_excerpt": "key",
                              "target_excerpt": "Dónde", "evidence": "Alleged spill."}]}
        with patch("catalog_translation_validation.request_review", side_effect=[
                verdict, {"contradiction": True, "evidence": "Missing key."},
                {"contradiction": False, "evidence": "The question is correct."}]):
            self.assertEqual(review_duplicate_pairs(req, target, "en", "es"), {0: "p1s2: Missing key."})
