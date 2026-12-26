import csv
import json
import tempfile
import unittest
from pathlib import Path

import repair_first as rp


class RuleTests(unittest.TestCase):
    def test_move_to_clause(self):
        text = "Il est parti, plein d'affectueuse et fidèle reconnaissance."
        edge = text.index("plein")
        cut = text.index("affectueuse")
        offsets = [0, edge, cut, len(text)]
        self.assertEqual(rp.recut(text, offsets, [0], cut, "fr"), 1)
        for barrier in (cut, edge, edge + 3):
            self.assertIsNone(rp.recut(text, offsets, [0, barrier], cut, "fr"))
        self.assertIsNone(rp.recut(text, [0, cut, len(text)], [], cut, "fr"))
        self.assertIsNone(rp.recut(text, offsets, [], edge, "fr"))

    def test_tied_or_overlong(self):
        text = "one two three, abc-de, four five six"
        a, b = text.index("abc"), text.index("four")
        c = (a + b) // 2
        self.assertEqual(2 * c, a + b)
        self.assertIsNone(rp.recut(text, [0, a, c, b, len(text)], [], c, "en"))
        text += " extra" * 50
        self.assertIsNone(rp.recut(text, [0, a, c, len(text)], [], c, "en"))

    def test_no_generic_truncation(self):
        for uid in [*rp.GERMAN, 139546, 0]:
            self.assertIsNone(rp.clean(uid, "Normal text} more text", "foreign_debris"))
        self.assertIsNone(rp.clean(1, "D ie Henrietta", "spaced_word"))
        self.assertEqual(rp.clean(1, "C opri\u0300", "combining_accent"), "C oprì")
        self.assertEqual(
            rp.clean(1, "gettar\xadsi anti-virus", "soft_hyphen"), "gettarsi anti-virus"
        )

    def test_punctuation_never_loses_words(self):
        row = {
            "lang": "en",
            "left_unit": "1",
            "right_unit": "2",
            "issue": "detached_punctuation",
            "char_offset": 5,
        }
        raw = "Hello, how are you?"
        spans = [[0, 1, 0, 1], [5, 2, 1, 3]]
        offsets = [0, 5, 7, len(raw)]
        result = rp.repair(row, raw, spans, [], offsets, {})
        self.assertEqual([p["text"] for p in result], ["Hello,", "how are you?"])
        for mark in ("-", "’", "“", "3"):
            self.assertIsNone(
                rp.repair(row, raw.replace(",", mark), spans, [], offsets, {})
            )
        self.assertIsNone(rp.repair(row, raw, spans, [5], offsets, {}))

    def test_reject_changed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "published.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Unexpected input"):
                rp.build(Path(tmp), Path(tmp))


@unittest.skipUnless(
    (rp.default / "split-audit/verified.jsonl").exists(), "Local frozen run"
)
class FrozenTests(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rp.build(rp.default, out)
            plans = json.loads((out / "repairs.json").read_text())
            with (out / "manual.csv").open(newline="") as f:
                held = list(csv.DictReader(f))
            issues = {r["issue"] for r in held}
            self.assertTrue(
                {
                    "ship_article",
                    "name_cut",
                    "prose_break",
                    "spaced_word",
                    "inside_word",
                }
                <= issues
            )
            changed = {u for p in plans.values() for u in p["units"]}
            self.assertFalse(
                changed.intersection(rp.affected(r)[0] for r in held if rp.affected(r))
            )
            self.assertNotIn(139546, changed)
            grouped = {tuple(p["location"]): [] for p in plans.values()}
            for p in plans.values():
                grouped[tuple(p["location"])].append(p)
            with (rp.default / "split-audit/verified.jsonl").open() as f:
                for line in f:
                    b, n, l, k, t, cs, _, offsets = json.loads(line)
                    for p in grouped.pop((b, n, l, k), []):
                        old = [(a, z) for _, u, a, z in cs if u in p["units"]]
                        parts = p["parts"]
                        self.assertEqual(old[0][0], parts[0]["lo"])
                        end = (
                            cs[-1][3]
                            if p["issue"] == "dropped_punctuation"
                            else old[-1][1]
                        )
                        self.assertEqual(end, parts[-1]["hi"])
                        base = cs[0][2]
                        for part in parts:
                            a, z = (
                                offsets[part["lo"] - base],
                                offsets[part["hi"] - base],
                            )
                            self.assertEqual(part["source"], rp.prompt(t[a:z], l))
                            if p["issue"] in {
                                "inside_word",
                                "detached_punctuation",
                                "dropped_punctuation",
                            }:
                                self.assertEqual(part["source"], part["text"])
                                self.assertFalse(
                                    any(
                                        m.start() < z < m.end()
                                        for m in rp.WORD.finditer(t)
                                    )
                                )
                        if p["issue"] == "foreign_debris":
                            self.assertIn(p["units"][0], rp.GERMAN)
                            self.assertEqual(
                                parts[0]["text"], parts[0]["source"].split("}")[0]
                            )
            self.assertFalse(grouped)
            takes = [
                json.loads(x) for x in (out / "requests.jsonl").read_text().splitlines()
            ]
            self.assertTrue(
                any(
                    "d'affectueuse" in t["text"] and t["kind"] == "passage"
                    for t in takes
                )
            )
            self.assertTrue(any(t["text"] == "d'affectueuse" for t in takes))
            self.assertFalse(
                any(t["text"] in ["quell'enorme", "Annuì."] for t in takes)
            )
            (out / "requests.jsonl").write_text("")
            with self.assertRaisesRegex(ValueError, "Changed artifact"):
                rp.verify(out)


if __name__ == "__main__":
    unittest.main()
