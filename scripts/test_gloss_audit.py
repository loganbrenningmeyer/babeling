import unittest

from scripts.lexicon.audit_glosses import flag


class GlossAuditTests(unittest.TestCase):
    def test_appended_quotation(self):
        gloss = 'liberty, freedom. 1688, Guy Miège, The Great French Dictionary. "Qu’y a-t-il de plus doux ?"'
        self.assertEqual(flag(gloss), ("dated quotation", "liberty, freedom"))

    def test_review_without_trimming(self):
        for text, reason in [
            ("1694, R. Burthogge, Essay upon Reason", "citation at start"),
            ("Pluriel de [[#it|]].", "markup"),
            ("? (définition à compléter)", "editor notice"),
        ]:
            self.assertEqual(flag(text), (reason, None))

    def test_legitimate_glosses(self):
        for text in [
            "the revolution of 1688",
            'a synonym for "liberty"',
            "freedom. Often figurative.",
        ]:
            self.assertEqual(flag(text), (None, None))


class ReviewTests(unittest.TestCase):
    def test_short_glosses_and_false_positives(self):
        from scripts.lexicon.review_glosses import decide

        for word, gloss, expected in [
            ("prépa", "Classe préparatoire aux grandes écoles", "Wrong language"),
            ("wi", "oui", "Wrong language"),
            ("aj", "auberge de jeunesse", "Untranslated expansion"),
            ("affres", "torment, torture, pain", None),
            ("alp", "TTYL/TTYA/cul8r; abbreviation of à la prochaine", None),
            ("⠘⠇", "£", None),
            ("joyeuseté", "?", "Editorial or missing"),
        ]:
            self.assertEqual(
                decide("fr", word, "noun", "en", gloss, {"eld-fr"}), expected
            )

    def test_markers(self):
        from scripts.lexicon.review_glosses import decide

        self.assertEqual(
            decide("fr", "x", "noun", "fr", "Commune^([1]).", set()), "Footnote marker"
        )
        self.assertEqual(
            decide("de", "x", "adj", "fr", "x\n# Forme de la déclinaison forte", set()),
            "Inflection dump",
        )
        self.assertEqual(
            decide("en", "x", "noun", "en", "Template:abbr of", set()),
            "Editorial or missing",
        )


class RepairTests(unittest.TestCase):
    def test_preserve_ordinals_and_reject_stale_records(self):
        from scripts.lexicon.repair_glosses import edit

        original = [
            {"ordinal": 1, "gloss": "?"},
            {"ordinal": 3, "gloss": "bad", "examples": ["ok"]},
        ]
        changes = {
            1: dict(action="suppress", gloss="?"),
            3: dict(action="replace", gloss="bad", replacement="good"),
        }
        self.assertEqual(
            edit(original, changes),
            [{"ordinal": 3, "gloss": "good", "examples": ["ok"]}],
        )
        self.assertEqual(original[1]["gloss"], "bad")
        with self.assertRaises(ValueError):
            edit(original, {1: dict(action="suppress", gloss="something else")})

    def test_prune_only_newly_lost_targets(self):
        import sqlite3
        from contextlib import closing

        from scripts.lexicon.publish import SCHEMA
        from scripts.lexicon.repair_glosses import prune_unreachable

        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(SCHEMA)
            db.execute(
                "INSERT INTO dict_entries VALUES ('en','walk','verb','fr',1,'walk',NULL,'[]')"
            )
            db.executemany(
                "INSERT INTO dict_form_entries VALUES ('en',?,?,?,NULL)",
                [
                    ("walked", "walk", "adj"),
                    ("things", "thing", "noun"),
                    ("others", "other", "noun"),
                ],
            )
            self.assertEqual(
                prune_unreachable(
                    db, [("en", "thing", "noun", "en"), ("en", "walk", "verb", "en")]
                ),
                [("en", "things", "thing", "noun", None)],
            )
