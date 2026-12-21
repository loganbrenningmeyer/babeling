import copy
import unittest

from french_saved_state import inspect_row


class SavedStateTests(unittest.TestCase):
    def setUp(self):
        a = {"align": {"srcToTgt": {"0": [1]}, "tgtToSrc": {"1": [0]}}}
        self.row = {
            "src_lang": "fr",
            "tgt_lang": "it",
            "word_id": 1,
            "par_id": 0,
            "sent_id": 0,
            "context_alignment": {"sentence": {}, "paragraph": {}},
        }
        for side, words, ids in (("src", ["dit"], [0]), ("tgt", ["«", "disse"], [1])):
            indices = list(range(len(words)))
            a[side] = {
                "words": words,
                "spaces": [""] * len(words),
                "sentToWordIds": {"0": indices},
                "parToWordIds": {"0": indices},
            }
            for level in ["sentence", "paragraph"]:
                self.row[side + "_" + level] = "".join(words)
                self.row["context_alignment"][level][side] = {
                    "global_word_ids": indices,
                    "highlighted_local_word_ids": ids,
                    "words": words,
                    "spaces": a[side]["spaces"],
                }
        self.page = {
            "directions": {"fr-it": {"reverse": False}},
            "alignments": {"fr-it": a},
        }

    def check(self, mapping=None):
        original = copy.deepcopy(self.row)
        flags = inspect_row(self.row, self.page, mapping or {})
        self.assertEqual(self.row, original)
        return flags

    def test_stable_and_source_sentence(self):
        self.assertEqual(self.check(), [])
        self.row["src_sentence"] = "dit-elle"
        self.assertEqual(self.check(), ["src_sentence_changed"])

    def test_removed_anchor(self):
        flags = self.check({"it": [0, None]})
        self.assertIn("word_id_removed", flags)
        self.assertIn("tgt_highlighted_removed", flags)

    def test_shifted_highlight_legacy_anchor(self):
        self.row["word_id"] = 0
        for part in self.row["context_alignment"].values():
            part["tgt"]["global_word_ids"] = [0, 2]
        flags = self.check({"it": [0, None, 1]})
        self.assertIn("tgt_highlighted_shifted", flags)
        self.assertNotIn("word_id_shifted", flags)

    def test_reversed_direction(self):
        self.page["directions"]["fr-it"]["reverse"] = True
        a = self.page["alignments"].pop("fr-it")
        self.page["alignments"]["it-fr"] = {
            "src": a["tgt"],
            "tgt": a["src"],
            "align": {"srcToTgt": {"1": [0]}},
        }
        self.assertEqual(self.check(), [])
        self.page["alignments"]["it-fr"]["align"]["srcToTgt"].clear()
        self.assertIn("source_links_changed", self.check())

    def test_negative_index(self):
        self.row["context_alignment"]["sentence"]["tgt"][
            "highlighted_local_word_ids"
        ] = [-1]
        with self.assertRaises(ValueError):
            self.check()
