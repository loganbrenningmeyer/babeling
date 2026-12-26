import unittest

from ja_catalog import bind
from ja_fragments import playback_words
from ja_release import batches
from ja_stage import resolve


class FragmentTests(unittest.TestCase):
    def test_units(self):
        for t, w in [
            ("言った。", "言った"),
            ("取って。", "取って"),
            ("話していました。", "話していました"),
            ("進まない。", "進まない"),
            ("盗んだ宝石", "盗んだ"),
            ("読んでいる。", "読んでいる"),
            ("立たなかった。", "立たなかった"),
            ("見えます。", "見えます"),
            ("書い て", "書い"),
            ("本で読む", "本"),
            ("家に行く", "家"),
        ]:
            with self.subTest(t=t):
                row = resolve({"ja": t, "source": ""})
                self.assertEqual(playback_words(row)[0][2], w)

    def test_binding(self):
        row = resolve(
            {"ja": "行った。", "source": "He went.", "sent": 2},
            overrides={0: ("行っ", "いっ")},
        )
        row["audio_words"] = playback_words(row)
        self.assertEqual(row["words"][0][2], "行っ")
        self.assertEqual(row["katakana"], "イッた。")
        self.assertEqual(row["audio_words"][0], [0, 3, "行った", "いった"])
        v = {"id": "v", "sha256": "ref"}
        pane = {"words": ["行っ", "た", "。"], "spaces": [""] * 3, "sentIds": [2] * 3}
        m = bind(row, pane, range(3), v)
        self.assertEqual(m[0]["asset"], m[1]["asset"])
        self.assertEqual(m[1]["surface"], "た")
        self.assertEqual(list(next(batches([row], [v]))["texts"].values()), ["イッタ"])
        self.assertEqual(playback_words(dict(row, parts=[])), row["words"])

    def test_additional_endings(self):
        for t, expected in [
            ("本だった。", ["本", "だった"]),
            ("行ったり来たり", ["行ったり", "来たり"]),
            ("青みがかった", ["青み", "がかった"]),
        ]:
            self.assertEqual(
                [u[2] for u in playback_words(resolve({"ja": t, "source": ""}))],
                expected,
            )
