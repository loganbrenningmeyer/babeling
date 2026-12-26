import base64
import io
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from arabic_policy import timing
from pipeline_v2 import arabic_image, spoken_overrides

import numpy as np
import soundfile as sf

from fleet import Fleet

from .cloud import check, rejudge
from .cloud_queue import SCHEMA, V2Fleet, audio_per_char
from .limits import PASSAGE_CAP
from .pt_worker import worker_source
from .words_check import longest_gap, omitted

TEXT = "Era uma tarde tranquila, e o vento soprava devagar entre as árvores do jardim antigo."


def wav(seconds):
    t = np.arange(int(seconds * 24000)) / 24000
    samples = (0.2 * np.sin(2 * np.pi * 220 * t) * 32767).astype("int16")
    out = io.BytesIO()
    sf.write(out, samples, 24000, format="WAV", subtype="PCM_16")
    return base64.b64encode(out.getvalue()).decode()


def fleet(folder, kind="passage", lang="pt", text=TEXT):
    """A V2Fleet over one job, without the qualification probes."""
    with closing(sqlite3.connect(folder / "queue.db")) as db, db:
        db.executescript(SCHEMA)
        db.execute("insert into meta values('lang',?)", (lang,))
        db.execute("insert into units values(1,?,?,?)", (lang, kind, text))
        db.execute("insert into jobs(id,unit,voice,kind,size) values(1,1,'v',?,?)", (kind, len(text)))
        db.execute("insert into source values(1,'key',null,null)")
        db.execute("insert into workers(id,stage) values('w','active')")
    f = V2Fleet.__new__(V2Fleet)
    f.folder, f.store, f.lang, f.arabic = folder, folder / "masters", lang, lang == "ar"
    f.sentence, f.expansion, f.scaler = False, None, None
    f.db = sqlite3.connect(folder / "queue.db")
    f.db.row_factory = sqlite3.Row
    f.store.mkdir()
    return f


def render(f, seconds, **changes):
    with f.db:
        job = f.lease(f.db.execute("select 'w' id,'s' session").fetchone())
        metrics = dict(
            bad=[False], seed=job["seed"], non_streaming=True, options={"split": False},
            token_limit=f.token_limit(job["kind"], [i[3] for i in job["items"]]),
        ) | changes
        result = f.receive(job, metrics, [["v", "1", wav(seconds)]])
        # The worker reports the upload, which closes the lease.
        f.db.execute("delete from leases")
        return result


def state(f):
    return tuple(f.db.execute("select state,attempt,reason from jobs").fetchone())


class CloudTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_worker_has_the_new_limit_and_safe_uploads(self):
        source = worker_source()
        self.assertIn(f"cap = {PASSAGE_CAP}", source)
        self.assertIn("if len(clips) == 8 or sum(len(c[2]) for c in clips) >= 4_000_000:", source)
        # The largest group: just under the flush size plus one maximum clip, base64.
        longest = 44 + int(PASSAGE_CAP / 12.5 * 24000) * 2
        self.assertLess(4_000_000 + longest * 4 // 3 + 100_000, 32_000_000)

    def test_long_take_is_accepted_under_the_new_limit(self):
        # 75 seconds exceeds every V1 ceiling.
        f = fleet(self.folder, text=TEXT * 8)
        self.assertEqual(render(f, 75)[1], 0)
        self.assertEqual(state(f)[0], "accepted")

    def test_old_image_profile_is_rejected(self):
        f = fleet(self.folder)
        with self.assertRaises(ValueError):
            render(f, 6, token_limit=575)

    def test_three_bad_takes_quarantine(self):
        f = fleet(self.folder)
        for _ in range(3):
            self.assertEqual(render(f, 6, bad=[True]), (0, 1))
        self.assertEqual(state(f)[:2], ("quarantine", 3))

    def test_skipped_words_return_to_the_queue(self):
        f = fleet(self.folder)
        render(f, 6)
        f.db.close()
        counts = check(self.folder, f.store, lambda path, lang: TEXT[:20] + TEXT[60:])
        self.assertEqual(counts, {"passed": 0, "retry": 1, "quarantine": 0})
        f.db = sqlite3.connect(self.folder / "queue.db")
        self.assertEqual(state(f), ("pending", 1, "omitted words"))

    def test_rejudge_restores_a_take_without_rendering(self):
        f = fleet(self.folder)
        render(f, 6)
        before = f.db.execute("select sha,attempt,bytes from jobs").fetchone()
        f.db.close()
        check(self.folder, f.store, lambda path, lang: "")
        with patch("pipeline_v2.words_check.omitted", return_value=False):
            self.assertEqual(rejudge(self.folder, f.store, False), {"restored": 1, "still rejected": 0})
            self.assertEqual(rejudge(self.folder, f.store, True), {"restored": 1, "still rejected": 0})
        f.db = sqlite3.connect(self.folder / "queue.db")
        self.assertEqual(state(f), ("accepted", 0, None))
        self.assertEqual(tuple(f.db.execute("select sha,attempt,bytes from jobs").fetchone()), tuple(before))
        self.assertEqual(f.db.execute("select verdict from checks").fetchone(), ("passed",))

    def test_leases_expire_in_time(self):
        f = fleet(self.folder)
        with f.db:
            f.lease(f.db.execute("select 'w' id,'s' session").fetchone())
            f.expire(time.time() + 3600)
        self.assertEqual(state(f)[0], "pending")


class ProbeFlagTest(unittest.TestCase):
    def passed_on(self, lang, kind, bad):
        with tempfile.TemporaryDirectory() as tmp:
            f = fleet(Path(tmp), lang=lang)
            f.tests = {"t": {"kind": kind, "items": [["v", str(i), "v", "x"] for i in range(len(bad))]}}
            with patch.object(Fleet, "probe", lambda self, r, event: event["bad"]):
                seen = f.probe({"id": "w"}, {"test": "t", "bad": bad})
            f.db.close()
            return not any(seen)

    def test_only_one_flagged_word_is_allowed(self):
        self.assertTrue(self.passed_on("ja", "word", [False, True]))
        self.assertTrue(self.passed_on("pt", "word", [True, False]))
        self.assertFalse(self.passed_on("ja", "word", [True, True]))
        self.assertFalse(self.passed_on("ja", "passage", [False, True]))
        self.assertFalse(self.passed_on("ko", "word", [False, True]))


class SpeedFloorTest(unittest.TestCase):
    def test_vowel_marks_do_not_count_as_extra_audio(self):
        plain, marked = "كتب الولد", "كَتَبَ الْوَلَدُ"
        self.assertAlmostEqual(
            audio_per_char("ar", [marked]) * len(marked),
            audio_per_char("ar", [plain]) * len(plain),
        )


class WordsCheckTest(unittest.TestCase):
    def test_complete_transcripts_pass(self):
        self.assertFalse(omitted("pt", TEXT, TEXT.lower().replace("á", "a")))
        self.assertFalse(omitted("ar", "وَكانَ كَبِيرُ مُهَنْدِسِيهِ الْجِنْرالُ.", "وكان كبير مهندسيه الجنرال"))
        self.assertFalse(omitted("ja", "きっとわたし、メイベルです。", "きっと私、メイベルです"))

    def test_missing_phrases_fail(self):
        self.assertTrue(omitted("pt", TEXT, TEXT[:20] + TEXT[60:]))
        self.assertTrue(omitted("pt", "O que aconteceu com você?", ""))
        self.assertGreater(longest_gap("ko", "그는 물고기의 얼굴을 보았다 그리고 아이의 얼굴을 보았다", "그는 얼굴을 보았다"), 24)


class NumberCheckTest(unittest.TestCase):
    def test_numbers_written_as_digits_still_match(self):
        self.assertFalse(omitted("pt", "trinta e quatro.", "34"))
        self.assertFalse(omitted("ko", "이십칠", "27"))
        self.assertFalse(omitted("ko", "스물일곱 살이었다", "27살이었다"))
        self.assertFalse(omitted("ar", "أَحَد عَشَر.", "11"))
        self.assertFalse(omitted("ar", "أَرْبَعَة وَاحِد خَمْسَة", "415"))

    def test_digits_do_not_hide_a_skipped_phrase(self):
        self.assertTrue(omitted("pt", "Eram trinta e quatro homens armados que esperavam na estrada.", "Eram 34."))
        self.assertTrue(omitted("pt", "quarenta e oito horas depois", "3"))


class SpokenOverrideTest(unittest.TestCase):
    rows = {("pt", "b:1:0:0", "word", "II"): {"queued": "II", "reading": "dois"}}

    def test_a_row_changes_only_the_voice_text_at_its_place(self):
        words = [{"span": [0, 2], "spoken": "II", "holds": [], "alternate": "x"}]
        used = set()
        _, out = spoken_overrides.apply("pt", "b:1:0:0", "II", [], words, used, self.rows)
        self.assertEqual((out[0]["spoken"], out[0]["span"], out[0]["alternate"]), ("dois", [0, 2], None))
        _, out = spoken_overrides.apply("pt", "b:2:0:0", "II", [], words, used, self.rows)
        self.assertEqual(out, words)
        self.assertEqual(used, set(self.rows))

    def test_an_edit_lands_in_its_own_clip(self):
        parts = [{"spoken": "II one two,"}, {"spoken": "three."}]
        out = spoken_overrides.spread(parts, {"queued": "II one two, three.", "reading": "dois one two, three."})
        self.assertEqual([p["spoken"] for p in out], ["dois one two,", "three."])

    def test_changed_queue_text_is_refused(self):
        words = [{"span": [0, 2], "spoken": "other", "holds": []}]
        with self.assertRaises(ValueError):
            spoken_overrides.apply("pt", "b:1:0:0", "II", [], words, set(), self.rows)


class ArabicPolicyTest(unittest.TestCase):
    def test_short_words_are_counted_in_letters(self):
        scope = {}
        exec(arabic_image.policy_source(), scope)
        args = ("مُرْهِقَةٍ", "word", scope["STUDIO"], 800, "x" * 80)
        self.assertGreater(scope["timing"](*args)[1], timing(*args)[1])
        longer = ("الْمُسْتَشْفَيَاتِ", "word", scope["STUDIO"], 800, "x" * 80)
        self.assertEqual(scope["timing"](*longer), timing(*longer))
        passage = ("مُرْهِقَةٍ", "passage", scope["STUDIO"], 800, "x" * 80)
        self.assertEqual(scope["timing"](*passage), timing(*passage))

if __name__ == "__main__":
    unittest.main()
