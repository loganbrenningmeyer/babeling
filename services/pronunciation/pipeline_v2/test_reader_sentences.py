import unittest
from unittest.mock import patch

from .reader_sentences import sentence
from .stage4 import sha


def held(flags, **changes):
    narration = {"span": [0, 16], "spoken": "Meu caro amigo,", "holds": ["check_neighbor"]}
    return {
        "text": "Meu caro amigo,",
        "location": "b:1:0:0",
        "status": "held",
        "words": [],
        "holds": [],
        "neighbors": {"b:1:0:1": flags},
        "narration": [narration | {"span": [0, 15]} | changes],
    }


class Neighbors(unittest.TestCase):
    def mode(self, row):
        return sentence("pt", row, {})[1]

    def test_continuation_alone_is_released(self):
        self.assertEqual(self.mode(held(["possible_continuation"])), "direct")

    def test_other_doubts_stay_held(self):
        self.assertEqual(self.mode(held(["possible_abbreviation"])), "reading_review")
        self.assertEqual(
            self.mode(held(["possible_continuation"], holds=["check_neighbor", "check_internal_boundary"])),
            "reading_review",
        )


class Split(unittest.TestCase):
    def test_a_fragment_of_a_cut_sentence_is_never_rendered(self):
        row = held([]) | {"location": "tour-du-monde:253:1:8"}
        for lang in ("ar", "ja", "ko", "pt"):
            self.assertEqual(sentence(lang, row, {}), ([], "split_reader_sentence"))


class Verified(unittest.TestCase):
    def test_verified_text_is_released_until_it_changes(self):
        row = held(["possible_abbreviation"], holds=["check_neighbor", "check_internal_boundary"])
        key = ("pt", "b:1:0:0", sha(row["text"].encode()))
        with patch("pipeline_v2.reader_sentences.verified", return_value={key}):
            self.assertEqual(sentence("pt", row, {})[1], "direct")
            changed = row | {"text": "Meu caro amigo;"}
            self.assertEqual(sentence("pt", changed, {})[1], "reading_review")
