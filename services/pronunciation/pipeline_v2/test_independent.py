import json
import sqlite3
import unittest
from unittest.mock import patch

from .attempts import dispatch
from .independent import SCHEMA, TABLES, populate
from .reader_sentences import bind_words, reader_units, sentence
from .sentence_render import selected


def part(a, b, s):
    return {"span": [a, b], "spoken": s, "holds": []}


def example(loc):
    return {
        "text": "Dr. X!",
        "location": loc,
        "status": "planned",
        "words": [part(0, 2, "Doutor")],
        "holds": [],
        "narration": [part(0, 3, "Doutor"), part(4, 6, "X!")],
    }


class Independent(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA + TABLES)
        self.voices = {"v1": [], "v2": []}
        self.page = {
            "lang": "pt",
            "book": "b",
            "page": 1,
            "edition": "e",
            "build": "b",
            "words": ["Dr.", "X!"] * 2,
            "spaces": [" ", " ", " ", ""],
            "sentIds": [4, 4, 5, 5],
            "parIds": [0] * 4,
        }

    def test_exact(self):
        units = dict(reader_units(self.page))
        self.assertNotEqual(units["b:1:0:4"]["unit_sha"], units["b:1:0:5"]["unit_sha"])
        populate(
            self.db,
            "pt",
            self.voices,
            [example(k) for k in units],
            {},
            {
                ("pt", k): u | {"edition": "e", "build": "b", "held": False}
                for k, u in units.items()
            },
        )
        self.assertEqual(
            self.db.execute("select count(*) from request").fetchone()[0], 4
        )
        self.assertEqual(
            self.db.execute("select count(*) from member").fetchone()[0], 4
        )
        for i, (loc, binding) in enumerate(
            self.db.execute("select location,binding from sentence order by location")
        ):
            self.assertEqual(json.loads(binding)["lo"], i * 2)
            ids = selected(self.db, {"profiles": {"pt": self.voices}}, "pt", loc)
            self.assertEqual(len(ids), 2)
            for request in ids:
                self.db.commit()
                job = dispatch(self.db, request)
                self.assertFalse(job["split"])
                self.assertEqual(job["items"][0][-1], "Doutor X!")

    def test_words(self):
        units = dict(reader_units(self.page))
        rows = [example(k) | {"words": [part(0, 2, "Doutor"), part(4, 5, "X")]}
                for k in units]
        populate(self.db, "pt", self.voices, rows, {},
                 {("pt", k): u | {"edition": "e", "build": "b", "held": False}
                  for k, u in units.items()})
        got = [
            (a, b, json.loads(x)["lo"], json.loads(x)["hi"])
            for a, b, x in self.db.execute(
                "select lo,hi,binding from word order by location,lo")
        ]
        # "Dr" binds to "Dr.", "X" to "X!" using page token positions.
        self.assertEqual(got, [(0, 2, 0, 1), (4, 5, 1, 2), (0, 2, 2, 3), (4, 5, 3, 4)])

    def test_word_guards(self):
        unit = dict(reader_units(self.page | {
            "words": ["ab-cd", "efgh"], "spaces": [" ", ""],
            "sentIds": [1, 1], "parIds": [0, 0]}))["b:1:0:1"]
        unit |= {"edition": "e", "build": "b"}
        got = bind_words(unit, [(0, 2), (3, 5), (6, 8)])
        self.assertEqual(
            [got[k][1] for k in ((0, 2), (3, 5), (6, 8))],
            ["inside_longer_reader_word"] * 3,
        )
        self.assertEqual(bind_words(unit, [(0, 5), (6, 10)])[6, 10][0]["lo"], 1)

    def test_held(self):
        units = dict(reader_units(self.page))
        populate(self.db, "pt", self.voices, [example("b:1:0:4")], {},
                 {("pt", "b:1:0:4"): units["b:1:0:4"] | {"held": True}})
        self.assertEqual(
            self.db.execute("select binding from sentence").fetchone(), (None,))
        self.assertEqual(self.db.execute("select count(*) from word").fetchone()[0], 0)

    def test_unbound(self):
        populate(self.db, "pt", self.voices, [example("a")], {}, None)
        with self.assertRaises(ValueError):
            selected(self.db, {"profiles": {"pt": self.voices}}, "pt", "a")

    def test_trailing_space(self):
        unit = dict(reader_units(self.page))["b:1:0:4"]
        row = example("b:1:0:4") | {"text": "Dr. X! "}
        row["words"] = [part(0, 2, "Doutor")]
        populate(self.db, "pt", self.voices, [row], {},
                 {("pt", "b:1:0:4"): unit | {"edition": "e", "build": "b", "held": False}})
        self.assertIsNotNone(self.db.execute("select binding from sentence").fetchone()[0])

    def test_drift(self):
        with self.assertRaises(ValueError):
            populate(
                self.db,
                "pt",
                self.voices,
                [example("a")],
                {},
                {("pt", "a"): {"text": "Different", "held": False}},
            )
        with self.assertRaises(ValueError):
            list(reader_units(self.page | {"sentIds": [4, 5, 4, 5]}))

    def test_no_group(self):
        row = example("a")
        row["narration"] = [part(0, 6, "Doutor X! Neighbor.") | {"group_id": "g"}]
        parts, mode = sentence(
            "pt", row, {"a": (row["text"], [part(0, 6, "Doutor X!")])}
        )
        self.assertEqual((mode, parts[0]["spoken"]), ("direct", "Doutor X!"))

    def test_arabic(self):
        r = example("a")
        r.update(
            text="أهلا بك",
            words=[part(0, 4, "أهلا"), part(5, 7, "بك")],
            narration=[part(0, 7, "أهلا بك")],
        )
        pieces = [part(0, 4, "أهلا") | {"pause": 160}, part(5, 7, "بك") | {"pause": 0}]
        with patch(
            "pipeline_v2.reader_sentences.planner", return_value=(pieces, "clauses")
        ):
            populate(self.db, "ar", self.voices, [r], {}, None)
        self.assertEqual(
            self.db.execute("select mode from sentence").fetchone()[0], "pieces"
        )
        self.assertEqual(
            self.db.execute(
                "select ordinal,pause_ms from member order by ordinal"
            ).fetchall(),
            [(0, 160)] * 2 + [(1, 0)] * 2,
        )
