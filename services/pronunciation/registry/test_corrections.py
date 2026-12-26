import unittest

from corrections import group_range, project_chars, rule


class RuleTests(unittest.TestCase):
    def test_ranges(self):
        for s, t, want in [
            ("on 27th.", "th", "27th"),
            ("10 th December", "th", "10 th"),
            ("EE. UU.”", "UU", "EE. UU."),
            ("qu'il vienne", "qu", "qu'il"),
            ("la Rue de la Santé.", "de", "Rue de la Santé"),
            ("“you ’re started", "re", "you ’re"),
        ]:
            a = s.index(t)
            lo, hi = group_range(s, a, a + len(t))
            self.assertEqual(s[lo:hi], want)
        self.assertIsNone(group_range("th", 0, 2))

    def test_offsets(self):
        t, owner = project_chars("  A & B  ", "en")
        self.assertEqual(t, "A and B")
        self.assertEqual(owner, [2, 3, 4, 4, 4, 5, 6])

    def test_hit_and_group(self):
        r = {
            "raw": "27th",
            "offsets": [0, 2, 4],
            "left": 2,
            "right": 4,
            "base": 40,
            "unit": 17,
        }
        d = rule(r, {"text": "th", "action": "group"})
        self.assertEqual(d["hit_tokens"], (41, 42))
        self.assertEqual(d["tokens"], (40, 42))

    def test_no_blank_fallback(self):
        r = {
            "raw": "Ji",
            "offsets": [0, 2],
            "left": 0,
            "right": 2,
            "base": 0,
            "unit": 1,
        }
        for k, status in [
            ("word", "suppress_isolated"),
            ("passage", "needs_narration"),
        ]:
            self.assertEqual(
                rule(r, {"text": "Ji", "action": "context_only", "kind": k})["status"],
                status,
            )
        with self.assertRaises(ValueError):
            rule(r, {"text": "II", "action": "context_only"})
