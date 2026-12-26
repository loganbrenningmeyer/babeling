import unittest

import arabic
from prepare import digest

from .plan import END, prepare, reconcile
from .policies import japanese, qwen, vocalized


def row(lang, text, i=0):
    return {
        "book": "example",
        "page": 1,
        "paragraph": 0,
        "id": i,
        "src": "Example",
        lang: text,
    }


class StageOne(unittest.TestCase):
    def test_long_and_reviewed(self):
        text = "사람이 " * 90 + "왔다."
        r = row("ko", text)

        def adapt(x):
            return qwen("ko", x, {}, {})

        result = prepare("ko", r, adapt, {})
        self.assertGreater(result["legacy_passages"], 1)
        (narration,) = result["narration"]
        self.assertEqual(narration["spoken"], text)
        self.assertIn("long_prompt", narration["holds"])
        self.assertEqual(len(result["words"]), 91)
        self.assertIn("stale_review", qwen("ko", r, {}, {"target_sha": "other"})[2])

    def test_korean_boundaries(self):
        text = "왔다. 갔다."
        r = row("ko", text)
        words, parts, _, _ = qwen("ko", r, {}, {})
        self.assertEqual([p["spoken"] for p in parts], ["왔다.", "갔다."])
        self.assertEqual(words[1]["span"], [4, 6])
        decision = {"target_sha": digest(text.encode()), "stop": 3}
        self.assertEqual(len(qwen("ko", r, {}, decision)[0]), 1)

    def test_portuguese(self):
        r = row("pt", "Tenho 27 livros.")
        words, parts, _, _ = qwen("pt", r, {}, {})
        self.assertEqual(words[1]["spoken"], "vinte e sete")
        self.assertEqual(parts[0]["spoken"], r["pt"])
        pair = list(
            reconcile(
                "pt",
                [row("pt", "O Sr."), row("pt", "Silva chegou.", 1)],
                lambda x: qwen("pt", x, {}, {}),
            )
        )
        self.assertTrue(all(x["status"] == "held" for x in pair))

    def test_dialogue(self):
        for s in [
            "«Sim!»",
            "「何？」と彼は思った。",
            "«O que aconteceu?», pensou ele.",
        ]:
            self.assertIsNone(END.search(s))
        self.assertTrue(END.search("行った。帰った。"))

    def test_arabic(self):
        r = row("ar", "كتاب 7")
        words, parts, _, _ = vocalized(r, {arabic.key(r): "كِتَابٌ 7"}, {})
        self.assertEqual(words[0]["span"], [0, 4])
        self.assertEqual(words[1]["span"], [5, 6])
        self.assertIn("numeric_review", parts[0]["holds"])
        self.assertTrue(vocalized(r, {}, {})[2])

    def test_japanese(self):
        r = row("ja", "猫")
        draft = {
            "ja": "猫",
            "source": "Example",
            "audio_words": [[0, 1, "猫", "ねこ"]],
            "holds": [],
            "full": "ねこ",
            "katakana": "ネコ",
            "hiragana": "ねこ",
            "key": "draft",
        }
        self.assertEqual(japanese(r, draft)[0][0]["spoken"], "ネコ")
        draft["source"] = "wrong"
        self.assertTrue(japanese(r, draft)[2])
