import unittest

import numpy as np

from .clauses import assemble, plan, seconds


class ArabicPlanning(unittest.TestCase):
    def setUp(self):
        self.fragment = "ذهب إلى الغابة " * 6
        text = self.fragment.strip() + "، " + self.fragment.strip() + "."
        self.row = {"text": text, "holds": []}
        self.unit = {"spoken": text, "span": [0, len(text)], "holds": ["long_prompt"]}

    def test_preserve_ownership(self):
        u = self.unit
        u["spoken"] = u["spoken"].replace("ذهب", "ذَهَبَ")
        parts, status = plan(self.row, u)
        self.assertEqual(status, "clauses")
        self.assertEqual([p["pause"] for p in parts], [130, 0])
        self.assertEqual(" ".join(p["spoken"] for p in parts), u["spoken"])
        self.assertEqual(
            " ".join(self.row["text"][slice(*p["span"])] for p in parts),
            self.row["text"],
        )
        self.assertTrue(all(2 <= seconds(p["spoken"]) <= 12 for p in parts))

    def test_hold_unpunctuated(self):
        text = self.row["text"].replace("،", " ")
        self.row["text"] = self.unit["spoken"] = text
        self.assertEqual(plan(self.row, self.unit), ([], "needs_linguistic_review"))

    def test_no_hold_bypass(self):
        self.unit["holds"].append("numeric_review")
        self.assertEqual(plan(self.row, self.unit), ([], "text_hold"))

    def test_short(self):
        self.unit["spoken"] = self.fragment
        self.assertEqual(plan(self.row, self.unit)[1], "whole")

    def test_mismatch(self):
        self.row["text"] = self.row["text"].replace("،", "؛")
        self.assertEqual(plan(self.row, self.unit), ([], "punctuation_mismatch"))

    def test_join(self):
        x = np.ones(48000) * 0.2
        y, centers = assemble([x, x], [250, 0])
        self.assertEqual(centers, [51000])
        self.assertEqual(len(y), 102000)
        self.assertFalse(y[48000:54000].any())
        with self.assertRaises(ValueError):
            assemble([x], [130, 0])
        with self.assertRaises(ValueError):
            assemble([x, x * 0], [130, 0])

    def test_exact_fallback(self):
        import hashlib
        from unittest.mock import patch

        from .clauses import EXCEPTIONS

        t = self.unit["spoken"].replace("، ", "—")
        self.row["text"] = self.unit["spoken"] = t
        digest = hashlib.sha256(t.encode()).hexdigest()
        with patch.dict(EXCEPTIONS, {digest: [18]}):
            parts, status = plan(self.row, self.unit)
            self.assertEqual(status, "linguistic_clauses")
            self.assertEqual("".join(p["spoken"] for p in parts), t)
            self.row["text"] = "ب" + t[1:]
            self.assertFalse(plan(self.row, self.unit)[0])
            EXCEPTIONS[digest] = [18, 18]
            self.row["text"] = t
            self.assertFalse(plan(self.row, self.unit)[0])
            self.unit["spoken"] = t + "!"
            self.assertFalse(plan(self.row, self.unit)[0])
