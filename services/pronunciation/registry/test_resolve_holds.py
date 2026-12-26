import unittest

from resolve_holds import boundary


class BoundaryTests(unittest.TestCase):
    def test_supported(self):
        for lang, text, reason in [
            ("de", "„Das ist gut.“", "typography"),
            ("en", "Mr. Smith called Dr. Brown.", "title"),
            ("fr", "M. Dupont est arrivé.", "title"),
            ("en", "Mrs. St. Clair arrived.", "saint"),
            ("de", "Es war der 2. Oktober.", "date"),
            ("en", "He entered No. 7.", "number"),
        ]:
            self.assertEqual(boundary(text, lang), (True, reason))
        self.assertTrue(boundary("She said:", "en", True)[0])

    def test_ambiguity(self):
        for text in [
            "She said:",
            "Mr. Smith. Then he left.",
            "It was St. Unknown.",
            "Dr. A. Smith arrived.",
            "What? Yes.",
            "Then… silence.",
            "and then he left.",
            "It stopped.” Then she left.",
            "He paused...",
        ]:
            self.assertFalse(boundary(text, "en")[0], text)
