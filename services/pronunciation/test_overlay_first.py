import unittest

from overlay_first import digest, receipt_blocks, regroup, route


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.raw = "First. Second."
        self.p = {
            "location": ["book", 1, "en", 0],
            "source_sha": digest(self.raw.encode()),
            "groups": [{"chars": [0, 14]}],
            "edits": {},
            "words": [
                {"chars": [0, 5], "tokens": [20, 21], "text": "First"},
                {"chars": [7, 13], "tokens": [21, 22], "text": "Second"},
            ],
        }
        self.cs = [[0, 1, 20, 22]]

    def build(self, add=(), drop=()):
        return regroup(
            self.raw, self.cs, [0, 7, 14], self.p, {"add": add, "remove": drop}
        )

    def test_shared_source(self):
        first, second = self.build([7])
        self.assertEqual(first["atomic_tokens"], second["atomic_tokens"])
        self.assertEqual(second["tokens"], [21, 22])
        self.assertEqual(
            route(first, None, {1: ("en", "passage", self.raw)}), "check_isolation"
        )
        self.assertEqual(
            route(first, None, {1: ("en", "passage", "First Second.")}), "whole_take"
        )
        self.assertEqual(route(first, 4, {}), "check_exact")
        self.assertEqual(receipt_blocks([first, second], {1}), {(20, 22)})

    def test_separate_recordings(self):
        self.cs = [[0, 1, 20, 21], [7, 2, 21, 22]]
        self.p["groups"] = [{"chars": [0, 7]}, {"chars": [7, 14]}]
        self.assertEqual(receipt_blocks(self.build(), {1}), {(20, 21)})
        (joined,) = self.build(drop=[7])
        self.assertEqual(route(joined, None, {}), "whole_take")
        self.assertEqual(joined["words"], [0, 2])

    def test_correction(self):
        raw = "l’ Uno"
        self.p.update(
            source_sha=digest(raw.encode()),
            edits={"1": [0, 6, "l’Uno"]},
            words=[{"text": "l’Uno", "chars": [0, 6], "tokens": [13, 15]}],
            groups=[{"chars": [0, 3]}, {"chars": [3, 6]}],
        )
        args = raw, [[0, 1, 13, 14], [3, 2, 14, 15]], [0, 3, 6], self.p
        with self.assertRaisesRegex(ValueError, "Split edit"):
            regroup(*args, None)
        (g,) = regroup(*args, {"add": [], "remove": [3]})
        self.assertEqual(g["text"], "l’Uno")

    def test_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, "Unsafe edge"):
            self.build([3])
        self.cs = [[0, 1, 20, 21], [7, 2, 22, 23]]
        with self.assertRaisesRegex(ValueError, "Physical span"):
            self.build()
        self.raw += "!"
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.build()
