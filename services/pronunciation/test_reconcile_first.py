import unittest

from reconcile_first import boundaries, edits_for, reconcile, rewrite


class ReconciliationTest(unittest.TestCase):
    def test_keep_neighbor(self):
        raw = "A " * 140 + "last. Next."
        # The second take contains both the final word and a new sentence.
        plan = reconcile(
            ("book", 1, "en", 0),
            raw,
            [[0, 1, 10, 11], [260, 2, 11, 13]],
            [0, 286],
            [0, 260, 286, len(raw)],
            [],
            {},
            {},
            set(),
        )
        main, following = plan["groups"]
        self.assertEqual(main["action"], "long_form_pilot")
        self.assertEqual(main["text"], raw[:286].strip())
        self.assertEqual(following["action"], "preserve_neighbor")
        self.assertEqual(main["atomic_tokens"], following["atomic_tokens"])

    def test_contraction_and_blocked_receipt(self):
        for blocked, action in [(set(), "single_take"), ({2}, "review")]:
            plan = reconcile(
                ("book", 1, "fr", 0),
                "l’idée.",
                [[0, 1, 3, 4], [2, 2, 4, 5]],
                [0],
                [0, 2, 7],
                [],
                {},
                {},
                blocked,
            )
            self.assertEqual(plan["groups"][0]["action"], action)
            self.assertEqual(plan["words"][0]["tokens"], [3, 5])
            self.assertEqual(plan["words"][0]["text"], "l’idée")

    def test_silent_slot(self):
        plan = reconcile(
            ("book", 1, "es", 0),
            "Hola! —",
            [[0, 1, 0, 2]],
            [0, 6],
            [0, 6, 7],
            [],
            {},
            {},
            set(),
        )
        self.assertEqual(
            [g["action"] for g in plan["groups"]], ["retain", "skip_silent"]
        )

    def test_only_pinned_title_pattern(self):
        flags = [
            (
                3,
                {
                    "issue": "sentence_abbreviated title",
                    "lang": "en",
                    "char_offset": "4",
                },
            )
        ]
        self.assertEqual(boundaries("Mr. Fogg", [0, 4], flags)[0], [0])
        self.assertEqual(boundaries("Mr. Other", [0, 4], flags)[0], [0, 4])

    def test_local_spelling(self):
        r = {"issue": "spaced_word", "detail": "l' Écho", "char_offset": "0"}
        change = edits_for(r, "l' Écho", "fr", {})
        self.assertEqual(rewrite("l' Écho", [change])[0], "l'Écho")
        self.assertIsNone(edits_for(r, "l' Autre", "fr", {}))
        with self.assertRaises(ValueError):
            rewrite("l' Écho", [change, change])
