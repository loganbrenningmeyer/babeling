import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from context_review import classify


class ContextTests(unittest.TestCase):
    def test_requires_dialogue(self):
        self.assertEqual(
            classify("She said:", "en", "", "“Yes!”", set()), "pass:dialogue_intro"
        )
        self.assertEqual(
            classify("She said:", "en", "", "Later.", set()), "open_ending"
        )

    def test_attribution(self):
        self.assertEqual(
            classify("dit Alice.", "fr", "Oui ! »", "", set()),
            "pass:speech_attribution",
        )
        self.assertEqual(
            classify("dit Alice.", "fr", "", "", set()), "noncapital_start"
        )

    def test_only_reviewed_edge(self):
        text = "Wait… Then go."
        self.assertEqual(classify(text, "en", "", "", {6}), "pass:reviewed_join")
        self.assertFalse(classify(text, "en", "", "", {5}).startswith("pass:"))
        self.assertFalse(
            classify("Stop. Then go.", "en", "", "", set()).startswith("pass:")
        )
        self.assertFalse(classify("Stop…", "en", "", "", set()).startswith("pass:"))
        self.assertEqual(
            classify("Try… again.", "en", "", "", set()), "pass:ellipsis_continuation"
        )
