import unittest

from arabic_semantic import recommend, screen, triage


class PassageChecks(unittest.TestCase):
    def test_opening_and_gap(self):
        self.assertEqual(
            screen("سيدي قال وهو", "قال قال وهو", "قال وهو", "سيدي قال وهو")[0], "retry"
        )
        self.assertEqual(
            screen(
                "وكانت تفوح من ورائهم رائحة",
                "وكانت تفوح منهم رائحة",
                "وكانت تفوح منهم رائحة",
                "وكانت تفوح من ورائهم رائحة",
            )[0],
            "retry",
        )
        self.assertNotEqual(
            screen("قفي وكرري", "وكرري", "قفي وكرري", "قفي وكرري")[0], "retry"
        )

    def test_expected_repetition_and_recognizer_noise(self):
        for text in ("قال قال وهو", "يا يا صديقي"):
            self.assertEqual(screen(text, text, text, text)[0], "keep")
        self.assertEqual(screen("صَاحَ.", "صاحر", "صاحر", "صاحم")[0], "retry")
        self.assertNotEqual(screen("صَاحَ.", "صاحر", "صاح", "صاحم")[0], "retry")
        self.assertEqual(screen("ثمانمئة", "800", "ثمانمئة", "ثمانمئة")[0], "review")
        self.assertEqual(screen("قال", "", "", "قال")[0], "review")

    def test_replacement_guard(self):
        original = ("قال قال وهو", "قال وهو")
        good = ("سيدي قال وهو", "سيدي قال وهو")

        def pick(pair, ok):
            return recommend(
                good[0], "unexpected repetition", original, [("a", pair, ok)], good[0]
            )

        self.assertEqual(pick(good, True), "a")
        self.assertIsNone(pick(good, False))
        self.assertIsNone(pick((good[0], "قال وهو"), True))
        self.assertIsNone(pick(original, True))

    def test_words_and_unpaired(self):
        row = {
            "id": 1,
            "unit": 1,
            "kind": "word",
            "voice": "test",
            "state": "accepted",
            "sha": "hash",
            "text": "صاح",
            "span_ms": 500,
        }
        self.assertFalse(triage([row], {}, {}))
        row["kind"] = "passage"
        self.assertEqual(triage([row], {}, {})[0]["action"], "review")


class ReleaseChecks(unittest.TestCase):
    def test_copied_audio_and_decoder_loops(self):
        import numpy as np

        from arabic_audit import repeated_audio

        sample = np.random.default_rng(369).normal(0, 0.1, 36000)
        self.assertTrue(repeated_audio(np.r_[sample, sample]))
        self.assertFalse(repeated_audio(sample))
        self.assertFalse(repeated_audio(np.zeros_like(sample)))
        text = "قال الفتى في الطريق"
        self.assertEqual(
            screen(text, text, "قال الفتى قال الفتى في الطريق", text)[0], "review"
        )
        self.assertEqual(screen("فوغ", "فوق", "فور", "فور")[0], "review")

    def test_single_token_retry(self):
        from arabic_recheck import recipe

        row = {"id": 50, "text": "صَاحَ.", "reason": "extra final consonant"}
        self.assertEqual(recipe(row, 1)[:2], ("صَاحَ", "word"))
        self.assertEqual(recipe(row, 2)[:2], ("صَاحَ.", "passage"))
        row["text"] = "قَالَ وَصَاحَ."
        self.assertEqual(recipe(row, 1)[1], "passage")

    def test_review_constraints(self):
        from arabic_qc import choices

        row = {"token": "current", "options": [], "id": 1, "blocked": False}
        for decision in (
            {"old": "original"},
            {"current": "hold"},
            {"current": "else.wav"},
            {},
        ):
            with self.assertRaises(ValueError):
                choices([row], decision)
        self.assertEqual(choices([row], {"current": "original"}), {})
        row["blocked"] = True
        with self.assertRaises(ValueError):
            choices([row], {"current": "original"})

    def test_staged_retake(self):
        import io
        import tempfile
        from pathlib import Path

        import numpy as np
        import soundfile as sf

        from arabic_qc import manifest
        from fleet import clip, digest

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            cache = folder / "qc/semantic"
            cache.mkdir(parents=True)
            buf = io.BytesIO()
            sf.write(buf, np.sin(np.arange(24000) * 0.2) * 0.1, 24000, format="WAV")
            data = buf.getvalue()
            (cache / "test.wav").write_bytes(data)
            option = {"file": "test.wav", "sha": digest(data)}
            hold = {"id": 1, "token": "current", "options": [option], "blocked": False}
            meta = {"signature": "v", "scope": "full", "image": "image", "store": temp}
            row = {
                "id": 1,
                "unit": 1,
                "voice": "Studio",
                "sha": "original",
                "kind": "passage",
                "spoken": "قال",
            }
            evaluation = meta, [row], [hold]
            decisions = {"current": "test.wav"}
            result = manifest(folder, evaluation, decisions, write=True)
            self.assertEqual(result, manifest(folder, evaluation, decisions))
            sha = result["assets"][0]["sha"]
            self.assertEqual(digest(clip(folder, sha).read_bytes()), sha)
            self.assertEqual(row["sha"], "original")
            clip(folder, sha).write_bytes(b"damaged")
            with self.assertRaises(ValueError):
                manifest(folder, evaluation, decisions)
            (cache / "test.wav").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                manifest(folder, evaluation, decisions)
