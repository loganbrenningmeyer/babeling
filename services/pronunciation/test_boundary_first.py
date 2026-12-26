import unittest

from boundary_first import plan, route


class BoundaryTests(unittest.TestCase):
    def classify(
        self, left, right, issue="possible_merged_slot", book="book", lang="en"
    ):
        pos = len(left)
        return route(
            {"issue": issue, "book": book, "lang": lang, "char_offset": pos},
            left + right,
            {0, pos},
            [0, pos],
        )[0]

    def test_terminal(self):
        self.assertEqual(self.classify("They returned. ", "Now we wait."), "split")
        for left in ("They returned.", "They came etc. ", "Dr. ", "And so on. "):
            self.assertEqual(self.classify(left, "Now we wait."), "review")

    def test_dialogue(self):
        self.assertEqual(
            self.classify("Niemand sagte: ", "„Hallo“", "sentence_colon + other"),
            "verify",
        )
        self.assertEqual(
            self.classify(
                "« Bonjour ! ", "dit-il", "sentence_French dialogue attribution"
            ),
            "verify",
        )
        self.assertEqual(
            self.classify("He paused... ", "then", "sentence_period + lowercase"),
            "review",
        )
        self.assertEqual(
            self.classify("A voice : ", "la voix", "sentence_colon + lowercase"), "join"
        )

    def test_name_is_scoped(self):
        for book, name, expected in [
            ("tour-du-monde", "Fogg", "join"),
            ("other", "Fogg", "review"),
            ("tour-du-monde", "Foggy", "review"),
        ]:
            self.assertEqual(
                self.classify(
                    "Herr ", name, "sentence_unpunctuated + other", book, "de"
                ),
                expected,
            )

    def test_no_brace_stripping(self):
        self.assertEqual(self.classify("{text.", "}", "brace_review"), "review")
        self.assertEqual(self.classify("text.", "} rest", "brace_review"), "review")
        self.assertEqual(self.classify("text.", "}", "brace_review"), "source")

    def test_crossing_edit(self):
        overlay = {
            "location": ["siddhartha", 39, "it", 1],
            "groups": [{"chars": [0, 3]}, {"chars": [3, 6]}],
            "edits": {"1": [0, 6, "l’Uno"]},
        }
        actions, groups = plan(
            "l’ Uno",
            [[0, 3, 13, 14], [3, 4, 14, 15]],
            [0, 3, 6],
            overlay,
            [
                {
                    "book": "siddhartha",
                    "char_offset": 3,
                    "issue": "sentence_hyphen or apostrophe",
                }
            ],
        )
        self.assertEqual(actions[0][2], "protect_edited_word")
        self.assertEqual(
            [(g["text"], g["tokens"]) for g in groups], [("l’Uno", [13, 15])]
        )
        with self.assertRaises(ValueError):
            plan("l’ Uno", [[0, 3, 13, 14], [3, 4, 14, 15]], [0, 3, 6], overlay, [])

    def test_shared_clip_coordinates(self):
        overlay = {
            "location": ["book", 1, "en", 1],
            "groups": [{"chars": [0, 15]}],
            "edits": {},
        }
        _, groups = plan(
            "First. Another.",
            [[0, 11, 30, 32]],
            [0, 7, 15],
            overlay,
            [{"book": "book", "issue": "possible_merged_slot", "char_offset": 7}],
        )
        self.assertEqual([g["tokens"] for g in groups], [[30, 31], [31, 32]])
        self.assertTrue(all(g["shares_audio"] for g in groups))
