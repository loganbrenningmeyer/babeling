import re
import unittest

from split_queue import joined, sentence

WORDS = re.compile(r"\w+(?:[-’']\w+)*")


class SentenceText(unittest.TestCase):
    def test_rejoins_a_word_split_between_recordings(self):
        self.assertEqual(joined(["by self-", "reproach he"]), "by self-reproach he")
        self.assertEqual(joined(["attraversa l’", "India"]), "attraversa l’India")
        self.assertEqual(joined(["pauvre Alice", ", cela"]), "pauvre Alice, cela")

    def test_keeps_closing_quotes_and_drops_the_next_opening_one(self):
        text = "Er rief: „Komm her.“ Dann ging er."
        self.assertEqual(sentence(text, 0, 4, WORDS), "Er rief: „Komm her.“")
        self.assertEqual(sentence(text, 4, 3, WORDS), "Dann ging er.")
        self.assertEqual(sentence("Fin. « Oui », dit-il.", 0, 1, WORDS), "Fin.")
        self.assertEqual(sentence("Fin. « Oui », dit-il.", 1, 2, WORDS), "« Oui », dit-il.")


if __name__ == "__main__":
    unittest.main()
