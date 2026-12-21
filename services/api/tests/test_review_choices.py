import unittest
from unittest.mock import patch

from api.services import review_choices as review


class ReviewChoices(unittest.TestCase):
    def test_arabic_review_preserves_marks_but_rejects_duplicate_spellings(self):
        self.assertEqual(review.blank_key({"sentence": "[كَتَبَ] سامي رسالة."}), "كَتَبَ")
        self.assertEqual(review.normalize("كَـتَبَ"), review.normalize("كتب"))
        self.assertNotEqual(review.normalize("أكل"), review.normalize("اكل"))

    def test_blind_audit_and_allow_list(self):
        def respond(prompt, data, schema):
            if prompt == review.GENERATE:
                return ["to murmur", "to shout", "to sing", "to laugh", "To whisper."]
            if prompt == review.CONTRAST:
                return ["to speak softly", "TO SHOUT"]
            choices = data["options"]
            if prompt == review.AUDIT:
                self.assertNotIn("key", data)
                self.assertEqual(len(choices), 6)
                labels = {"to murmur": "MAYBE", "to whisper": "YES", "to speak softly": "YES"}
                return {k: labels.get(v, "NO") for k, v in choices.items()}
            self.assertEqual(set(choices.values()), {"to shout", "to sing", "to laugh"})
            return list(choices)

        with patch.object(review, "ask", side_effect=respond) as calls:
            self.assertCountEqual(review.generate({"key": "to whisper"}), ["to shout", "to sing", "to laugh"])
            self.assertEqual(calls.call_count, 4)

    def test_fail_closed(self):
        for labels, selection in [
            (["MAYBE", "NO", "NO", "NO"], []),
            (["YES", "NO", "NO", "MAYBE"], []),
            (["YES", "NO", "NO", "NO"], ["1", "1", "3"]),
            (["YES", "NO", "NO", "NO"], ["1", "2", "0"]),
            (["YES", "NO", "NO", "NO"], []),
        ]:
            answers = [["a", "b"], ["c"], dict(zip("0123", labels)), selection]
            with patch.object(review.random, "shuffle"), patch.object(review, "ask", side_effect=answers):
                self.assertIsNone(review.generate({"key": "d"}))

    def test_blank_is_solved_without_exposing_lemma_and_fails_independently(self):
        card = dict(sentence="Elle [chante] ici.", language="fr", answer_language="en",
                    key="to sing", lemma="chanter", pos="verb")
        for alternative in ("WRONG", "MATCH", "BAD"):
            def respond(prompt, data, schema):
                if "forms" in data:
                    self.assertNotIn("lemma", data)
                    self.assertEqual(data["sentence"], "Elle ____ ici.")
                    return {"grades": ["WRONG", alternative, "WRONG", "MATCH"],
                            "meaning": ["m1", "m2", "m3"]}
                if "options" in data:
                    self.assertNotIn("key", data)
                    return {"shortlist": ["b1", "b2", "b3"],
                            "blank": {"b0": "YES", "b1": "NO", "b2": "NO", "b3": "NO"},
                            "meaning": {"m0": "YES", "m1": "NO", "m2": "NO", "m3": "NO"}}
                return {"meaning": ["to talk", "to dance", "to run"],
                        "blank": ["parle", "danse", "court"]}

            with patch.object(review.random, "shuffle"), patch.object(review, "ask", side_effect=respond) as calls:
                meanings, forms = review.generate_both(card)
                self.assertEqual(calls.call_count, 4)
                self.assertEqual(meanings, ["to talk", "to dance", "to run"])
                self.assertEqual(forms, ["parle", "danse", "court"] if alternative == "WRONG" else None)

    def test_only_one_contiguous_span(self):
        self.assertEqual(review.blank_key({"sentence": "Elle [tient à] sa photo."}), "tient à")
        for sentence in ["Il [ne] voit [rien].", "Qu’en pensez[-vous] ?", "No span"]:
            self.assertIsNone(review.blank_key({"sentence": sentence}))
