import unittest

from linguistic_first import decide


class LinguisticTests(unittest.TestCase):
    def check_route(self, reason, context, votes):
        return decide(
            {"reason": reason, "context": context, "issue": ""},
            dict(zip(["o", "g", "ref", "focus"], votes)),
            None,
        )[0]

    def test_repetition(self):
        self.assertEqual(
            self.check_route("terminal_capital", "Knock!  | Knock!", "BB"), "U"
        )
        self.assertEqual(
            self.check_route("terminal_capital", "He ran.  | She waited.", "BB"), "B"
        )

    def test_guard_against_disagreement(self):
        self.assertEqual(self.check_route("ellipsis", "He ... | paused", "BC"), "U")
        self.assertEqual(self.check_route("ellipsis", "He ... | paused", "BCC"), "C")
        self.assertEqual(self.check_route("ellipsis", "He ... | paused", "BCCB"), "U")
        self.assertEqual(self.check_route("ellipsis", "He ... | paused", "C"), "U")

    def test_scope(self):
        self.assertEqual(self.check_route("heading", "THE | FERRYMAN", "CC"), "U")
        self.assertEqual(self.check_route("revisit_cut", "any | text", "BB"), "D")
        self.assertEqual(self.check_route("title_name", "Herr | Fogg", "BB"), "C")
        self.assertEqual(self.check_route("terminal_brace", "Text | }", "BB"), "S")

    def test_quote(self):
        self.assertEqual(
            self.check_route("quoted_or_layout_clause", "„Was?“,  | fragte er", "BB"),
            "B",
        )
        self.assertEqual(
            self.check_route("quoted_or_layout_clause", "Er sagte,  | ja", "BB"), "U"
        )
