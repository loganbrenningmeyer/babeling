import unittest
from copy import deepcopy

from ja_catalog import bind
from ja_check import hit, norm, recommend, retry
from ja_stage import resolve


class StageTests(unittest.TestCase):
    def test_context(self):
        def prompt(s, source=""):
            return resolve({"ja": s, "source": source})["katakana"]

        self.assertEqual(prompt("もう十分だ。"), "もうジュウブンだ。")
        self.assertEqual(
            prompt("十分ください。", "Give me ten minutes."), "ジュップンください。"
        )
        self.assertEqual(prompt("彼は十分待った。"), "彼は十分待った。")
        self.assertEqual(
            prompt("部屋は空だった。", "It was empty."), "部屋はカラだった。"
        )
        self.assertEqual(prompt("空。", "sky"), "ソラ。")
        self.assertEqual(
            prompt("三本は500円、10％。"), "サンボンはゴヒャクエン、ジュッパーセント。"
        )
        self.assertEqual(prompt("一月一日、七時半。"), "イチガツツイタチ、シチジハン。")
        self.assertEqual(prompt("2.5km"), "ニーテンゴキロメートル")
        self.assertEqual(
            resolve({"ja": "東京へ。", "source": ""}, {"東京": "とうきょう"})[
                "katakana"
            ],
            "トウキョウへ。",
        )

    def test_bind(self):
        row = {"ja": "空の箱と空。", "sent": 3, "source": "Empty and sky."}
        r = resolve(row, overrides={0: ("空", "から"), 4: ("空", "そら")})
        pane = {"words": list(row["ja"]), "spaces": [""] * 6, "sentIds": [3] * 6}
        before = deepcopy(pane)
        v = {"id": "f", "sha256": "ref"}
        clips = bind(r, pane, range(6), v)
        self.assertEqual(before, pane)
        self.assertEqual([clips[i]["reading"] for i in (0, 4)], ["から", "そら"])
        self.assertNotEqual(clips[0]["asset"], clips[4]["asset"])
        self.assertNotEqual(clips[0], bind(r, pane, range(6), dict(v, id="m"))[0])
        with self.assertRaises(ValueError):
            bind(r, pane, [4], v)
        with self.assertRaises(ValueError):
            resolve(row, overrides={2: ("空", "そら")})
        with self.assertRaises(ValueError):
            resolve(row, overrides={8: ("空", "そら")})

    def test_screen(self):
        self.assertTrue(hit("じゅっぷん", "じっ|ぷん", False))
        self.assertEqual(norm("とうきょう"), norm("とーきょー"))
        take = {
            "qc": "",
            "screenRate": 0,
            "screenHit": True,
            "ending": True,
            "seconds": 1,
            "rate": 5,
        }
        self.assertFalse(retry(take, False))
        bad = dict(take, screenRate=0.5, screenHit=False)
        self.assertTrue(retry(bad, False))
        self.assertEqual(recommend(bad, take, False), "compare retry")
        self.assertEqual(recommend(bad, bad, False), "hold original")
        self.assertEqual(recommend(take, bad, False), "keep original")

    def test_manual_segments(self):
        from ja_catalog import manual_passage
        from ja_release import batches

        d = {"words": [[0, 1, "空", "から"], [2, 3, "空", "そら"]], "cuts": [2]}
        x = manual_passage({"ja": "空、空。"}, d)
        self.assertEqual([s["katakana"] for s in x["parts"]], ["カラ、", "ソラ。"])
        plan = list(batches([x], [{"id": "m", "sha256": "a"}]))
        self.assertEqual([len(b["texts"]) for b in plan], [2, 2])
        with self.assertRaises(ValueError):
            manual_passage({"ja": "空の空。"}, d)
