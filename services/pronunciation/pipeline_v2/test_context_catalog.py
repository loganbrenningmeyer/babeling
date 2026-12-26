import unittest

from .context_catalog import REPAIRS, contextual, heading, replacement
from .reports.preparation import neighbor, probe
from .review_catalog import digest


class ContextTests(unittest.TestCase):
    def test_heading(self):
        r = {"location": "book:3:0:0", "text": "XIV。", "source": "XIV."}
        self.assertEqual(heading(r)[:2], [0, 3])
        self.assertIsNone(heading(r | {"source": "XV."}))
        self.assertIsNone(heading(r | {"location": "book:3:0:1"}))

    def test_context(self):
        self.assertEqual(contextual("先生方", 2, 3, "がた"), "がた")
        self.assertIsNone(contextual("地方", 1, 2, "がた"))
        self.assertEqual(contextual("J・B", 0, 1, ""), "じぇい")
        self.assertIsNone(contextual("John", 0, 1, ""))
        self.assertEqual(contextual("サヴィル・ロウ", 0, 7, ""), "さゔぃるろう")
        self.assertIsNone(contextual("18—年", 0, 2, "じゅうはち"))
        self.assertEqual(
            contextual("117号", 0, 3, "ひゃくじゅうなな"), "ひゃくじゅうなな"
        )

    def test_stale_target(self):
        for lang, loc, _ in REPAIRS:
            self.assertIsNone(
                replacement(
                    lang,
                    {
                        "location": loc,
                        "target_sha": "changed",
                        "text": "小切手は本物だった。」",
                    },
                )
            )

    def test_independent_votes(self):
        a, b = "book:1:1:0", "book:1:1:1"

        def side(loc, other, text):
            return {
                "location": loc,
                "source": text,
                "text": text,
                "holds": [],
                "neighbors": {other: ["possible_continuation"]},
                "status": "held",
                "narration": [
                    {
                        "span": [0, len(text)],
                        "spoken": text,
                        "holds": ["check_neighbor"],
                    }
                ],
            }

        x, y = side(a, b, "Eu,"), side(b, a, "também.")
        key = digest(["pt", a, b, "Eu,", "também.", "Eu,", "também."])
        self.assertNotIn("prompt", neighbor("pt", x, y, [{key: "J"}, {key: "P"}]))
        report = neighbor("pt", x, y, [{key: "J"}, {key: "J"}])
        self.assertEqual(report["prompt"], "Eu, também.")
        self.assertTrue(report["review_only"])
        y["source"] = "different"
        self.assertNotIn("prompt", neighbor("pt", x, y, [{key: "J"}, {key: "J"}]))

    def test_no_automatic_launch(self):
        r = {"location": "b", "target_sha": "abc", "holds": []}
        p = {"spoken": "Olá.", "span": [0, 4], "holds": ["monitored_whole"]}
        q = probe("pt", r, p, {"v1": [], "v2": []})
        self.assertEqual(set(q["lookups"]), {"v1", "v2"})
        self.assertFalse(q["allow_split"])
        self.assertTrue(q["review_only"])
        self.assertEqual(q["batch_size"], 1)
        self.assertIsNone(probe("pt", r, p | {"holds": ["check_neighbor"]}, {}))
