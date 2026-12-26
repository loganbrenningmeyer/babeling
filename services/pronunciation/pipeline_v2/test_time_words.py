import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from .time_words import arabic_words, check, fold, locate, map_tokens, open_out, pending, time_all


class TimeWordsTest(unittest.TestCase):
    def test_locate_skips_punctuation_and_keeps_order(self):
        self.assertEqual(locate(["não", "não"], "Não, não!"), [(0, 3), (5, 8)])
        self.assertEqual(locate(["guardachuva"], "guarda-chuva."), [(0, 12)])
        self.assertIsNone(locate(["sim"], "Não."))

    def test_lowercasing_never_moves_a_position(self):
        text = "Straße İzmir groß"
        self.assertEqual(len(fold(text)), len(text))
        self.assertEqual(locate(["STRASSE"], "Straße"), None)
        self.assertEqual(locate(["straße", "İzmir", "Groß"], text), [(0, 6), (7, 12), (13, 17)])

    def test_arabic_words_refuses_digits(self):
        self.assertEqual(arabic_words("«أَبَدًا.")[0][2], "أبدا")
        self.assertIsNone(arabic_words("سنة 1920"))

    def test_reader_tokens_take_times_from_a_different_prompt(self):
        # The reader shows kanji, the prompt spells the reading.
        units = [[0, 2, 0.1, 0.5], [3, 5, 0.6, 0.9]]
        self.assertEqual(
            map_tokens(["みろ", "。", "来い"], ["", " ", ""], "みろ。来い", units),
            [[0.1, 0.5], None, [0.6, 0.9]],
        )
        self.assertEqual(map_tokens(["Dr", ".", "Só"], ["", " ", ""], "Doutor Só", [[0, 6, 0, 1], [7, 9, 1, 2]]),
                         [[0, 1], None, [1, 2]])

    def test_words_read_differently_share_one_time(self):
        units = [[0, 6, 0.0, 1.0], [6, 7, 1.0, 1.2]]
        self.assertEqual(
            map_tokens(["二百", "年", "も"], ["", "", ""], "ニヒャクネンも", units),
            [[0.0, 1.0], [0.0, 1.0], [1.0, 1.2]],
        )

    def test_vowel_marks_do_not_block_the_match(self):
        self.assertEqual(map_tokens(["أبدا"], [""], "أَبَدًا", [[0, 7, 0.0, 1.0]]), [[0.0, 1.0]])

    def test_check(self):
        self.assertIsNone(check([[0, 1, 0, 0.5], [2, 3, 0.5, 1]], 1))
        self.assertEqual(check([[0, 1, 0.5, 1], [2, 3, 0.1, 0.2]], 1), "words out of order")
        self.assertEqual(check([[0, 1, 0, 2]], 1), "outside the recording")
        self.assertEqual(check(None, 1), "no words")

    def test_run_resumes_and_isolates_a_bad_recording(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            db = sqlite3.connect(folder / "queue.db")
            db.executescript(
                "create table meta(key,value); create table jobs(id,kind,state,sha,seconds);"
                "create table takes(job,sha,prompt); insert into meta values('lang','pt');"
            )
            for job, prompt in ((1, "um"), (2, "boom"), (3, "dois")):
                db.execute("insert into jobs values(?,'passage','accepted',?,1.0)", (job, f"s{job}"))
                db.execute("insert into takes values(?,?,?)", (job, f"s{job}", prompt))
            db.commit()
            db.close()

            def run(lang, batch):
                if any(item["prompt"] == "boom" for item in batch):
                    raise RuntimeError("bad")
                return [([[0, len(i["prompt"]), 0.0, 0.5]], None) for i in batch]

            out = open_out(folder / "out.db")
            lang, items = pending(folder, out)
            time_all(run, lang, items, out, "qwen", report=lambda line: None)
            rows = out.execute("select job,status,units from timings order by job").fetchall()
            self.assertEqual([r[1] for r in rows], ["ok", "held", "ok"])
            self.assertEqual(json.loads(rows[0][2]), [[0, 2, 0.0, 0.5]])
            self.assertEqual(pending(folder, out)[1], [])
            out.close()

    def test_vowel_marks_do_not_break_matching_in_long_arabic(self):
        words = "قال إنه لا يمكن أن يكون هنا لأنني أعرف أن ذلك من حين إلى حين".split()
        marked = ["".join(c + "\u064e" for c in w) for w in words]
        units, at = [], 0
        for n, word in enumerate(marked):
            units.append([at, at + len(word), float(n), n + 0.5])
            at += len(word) + 1
        times = map_tokens(words, [" "] * len(words), " ".join(marked), units)
        self.assertEqual(times, [[float(n), n + 0.5] for n in range(len(words))])


if __name__ == "__main__":
    unittest.main()
