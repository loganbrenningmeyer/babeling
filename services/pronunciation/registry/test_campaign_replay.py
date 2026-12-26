import unittest

from campaign_packets import signature  # isort: skip
import sentence_queue as q

from campaign_maps import combine
from campaign_replay import checked_votes, connected_hold, spans


def packet(page=1):
    doc = {
        "loc": ["example", page, "en", 0],
        "source": "A. B.",
        "text": "A. B.",
        "left": "Wait.",
        "right": "Go.",
    }
    doc["key"] = signature(doc)
    return doc


def answers(doc):
    for p, t, c in [(0, "left", "P"), (2, "internal", "S"), (5, "right", "P")]:
        yield {
            "packet": doc["key"],
            "position": p,
            "kind": t,
            "label": c,
            "point": signature([doc["key"], t, p]),
        }


class ReplayTests(unittest.TestCase):
    def test_split_ownership(self):
        raw = "A. B."
        doc = dict(
            packet(),
            source_sha=q.digest(raw.encode()),
            tokens=[7, 9],
            chars=[0, 5],
            printed=raw,
        )
        cuts = [(2, "internal", "S")]
        para = (raw, [(0, 24, 7, 8), (3, 25, 8, 9)], [], [0, 3, 5])
        self.assertEqual(
            [r["tokens"] for r in spans(doc, cuts, para)], [[7, 8], [8, 9]]
        )
        self.assertEqual(spans(doc, cuts, (*para[:3], [0, 2, 5])), [])

    def test_ambiguous_and_malformed(self):
        x = packet()
        rows = list(answers(x))
        rows[1]["label"] = "U"
        self.assertEqual(checked_votes([x], rows)[x["key"]][1][-1], "U")
        for bad in [
            rows[:2],
            rows + rows[:1],
            [rows[0], dict(rows[1], position=3), rows[2]],
            [rows[0], dict(rows[1], label="replace"), rows[2]],
        ]:
            with self.assertRaises((AssertionError, KeyError)):
                checked_votes([x], bad)

    def test_changed_source_and_context(self):
        x = packet()
        for k in ["source", "left", "right", "text"]:
            with self.assertRaises(AssertionError):
                checked_votes([dict(x, **{k: "changed"})], answers(x))

    def test_repeated_text(self):
        x, y = packet(), packet(2)
        with self.assertRaises(AssertionError):
            checked_votes([x, y], answers(x))
        self.assertEqual(len(checked_votes([x, y], [*answers(x), *answers(y)])), 2)

    def test_dependency(self):
        self.assertTrue(connected_hold({"one", "two"}, {"one"}))
        self.assertFalse(connected_hold({"one", "two"}, {"one", "two"}))

    def test_continuation(self):
        a = {
            "location": ("b", 1, "en", 4),
            "tokens": [12, 15],
            "text": "Wait",
            "page_end": True,
        }
        b = {"location": ("b", 2, "en", 0), "tokens": [0, 3], "text": "for me."}
        self.assertEqual(combine([a, b])["members"][1]["group_chars"], [5, 12])
        with self.assertRaises(AssertionError):
            combine([a, dict(b, tokens=[1, 3])])
        with self.assertRaises(AssertionError):
            combine([a, a])
