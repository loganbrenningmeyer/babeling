import unittest
from unittest.mock import patch

from japanese import kana, prepare_reading, word_key


class JapaneseTests(unittest.TestCase):
    def test_sense_key(self):
        self.assertNotEqual(
            word_key("F", "v1", "空", "から"), word_key("F", "v1", "空", "そら")
        )
        self.assertNotEqual(
            word_key("F", "v1", "空", "そら"), word_key("M", "v1", "空", "そら")
        )
        self.assertEqual(kana("じゅっぷん", True), "ジュップン")

    @patch("japanese.tokenizer")
    def test_repeated_spans(self, tok):
        tok.return_value.tokenize.return_value = []
        text = "空の箱と空。"
        d = prepare_reading(
            text, [(0, 1, "空"), (4, 5, "空")], "からのはことそら|から|そら"
        )
        self.assertEqual(d["hiragana"], "からの箱とそら。")
        self.assertEqual(d["katakana"], "カラの箱とソラ。")

    def test_hold_bad_edits(self):
        for spec in [
            "そら",
            "そら|空",
            "そら|から",
            "そら|そら|そら",
            "そら|そら。",
            "そら|",
        ]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                prepare_reading("空", [(0, 1, "空")], spec)
        with self.assertRaises(ValueError):
            prepare_reading("空", [(0, 1, "方")], "かた|かた")
