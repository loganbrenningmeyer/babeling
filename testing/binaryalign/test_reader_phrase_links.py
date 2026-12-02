"""Regression tests for French phrase highlights on saved reader payloads."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from api.services.aligner import saved_reader_alignment


def token_block(words):
    # Match the camelCase payload stored by the reader, including JSON object keys.
    indices = list(range(len(words)))
    return {
        "words": words, "spaces": [" "] * (len(words) - 2) + ["", ""],
        "sentIds": [0] * len(words), "parIds": [0] * len(words),
        "sentToParIds": {"0": 0}, "parToSentIds": {"0": [0]},
        "sentToWordIds": {"0": indices}, "parToWordIds": {"0": indices},
    }


class ReaderPhraseLinksTest(unittest.TestCase):
    def setUp(self):
        self.page = {
            "src": token_block("Elle a repris du poil de la bête .".split()),
            "tgt": token_block("She bounced back .".split()),
            "align": {"srcToTgt": {"2": [1, 2]}, "tgtToSrc": {"1": [2], "2": [2]}},
        }
        dictionary = patch("api.services.aligner.french_verb_phrases", return_value={"reprendre du poil de la bête"})
        self.lookup = dictionary.start()
        self.addCleanup(dictionary.stop)

    def test_old_page_gains_reciprocal_links_without_changing_stored_data(self):
        original = deepcopy(self.page)
        updated = saved_reader_alignment(self.page, "fr", "en")
        forward, inverse = updated["align"]["srcToTgt"], updated["align"]["tgtToSrc"]
        self.assertEqual(forward, {2: [1, 2], 4: [1, 2], 7: [1, 2]})
        self.assertEqual(inverse, {1: [2, 4, 7], 2: [2, 4, 7]})
        self.assertEqual(self.page, original)
        self.assertIs(updated["src"], self.page["src"])
        self.assertIs(updated["tgt"], self.page["tgt"])
        self.assertEqual(saved_reader_alignment(updated, "fr", "en"), updated)

    def test_empty_conflicting_or_punctuation_only_evidence_leaves_blanks(self):
        for links in ({}, {"2": [1], "4": [2]}, {"2": [3]}):
            with self.subTest(links=links):
                self.page["align"]["srcToTgt"] = links
                self.page["align"]["tgtToSrc"] = {
                    str(j): [int(i) for i, targets in links.items() if j in targets]
                    for targets in links.values() for j in targets
                }
                self.assertIs(saved_reader_alignment(self.page, "fr", "en"), self.page)

    def test_other_directions_and_legacy_shapes_keep_their_payloads(self):
        self.assertIs(saved_reader_alignment(self.page, "en", "fr"), self.page)
        del self.page["src"]["sentToWordIds"]
        self.assertIs(saved_reader_alignment(self.page, "fr", "en"), self.page)
        self.lookup.assert_not_called()

    def test_out_of_range_saved_ids_do_not_attach_to_another_word(self):
        self.page["tgt"]["sentToWordIds"]["0"] = [-1, 0, 1, 2]
        self.assertIs(saved_reader_alignment(self.page, "fr", "en"), self.page)

    def test_inconsistent_sentence_ids_do_not_share_across_a_boundary(self):
        self.page["src"]["sentIds"][7] = 1
        self.assertIs(saved_reader_alignment(self.page, "fr", "en"), self.page)
