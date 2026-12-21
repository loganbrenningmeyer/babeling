import unittest
from unittest.mock import patch

import numpy as np

from api.routes.pronounce import pause_cut, pronounce, trim_expression, trim_word_tail
from api.schemas.pronounce import PronounceRequest


class PauseCutTest(unittest.TestCase):
    # At 1 kHz each sample represents 1 ms.
    def test_late_mark_keeps_quiet_onset_after_colon(self):
        samples = np.repeat([4000, 0, 95, 4000], [200, 350, 90, 210])
        self.assertEqual(pause_cut(samples, 1000, marked_start=0.78), 500)

    def test_requires_one_unambiguous_pause(self):
        for levels, lengths in [
            ([4000], [800]),
            ([4000, 0, 4000, 0, 4000], [160, 180, 160, 180, 160]),
            ([0, 4000], [180, 400]),
            ([4000, 0], [400, 180]),
        ]:
            with self.subTest(lengths=lengths):
                self.assertIsNone(pause_cut(np.repeat(levels, lengths), 1000, marked_start=0.5))

    def test_low_level_noise_in_arabic_cue_gap(self):
        samples = np.repeat([4000, 0, 90, 0, 4000], [650, 150, 20, 180, 550])
        self.assertIsNone(pause_cut(samples, 1000, marked_start=1.0))
        self.assertEqual(pause_cut(samples, 1000, marked_start=1.0, silence_db=-45), 950)

class PronunciationTailTest(unittest.TestCase):
    def test_removes_detached_breath_even_if_it_crosses_speech_threshold(self):
        samples = np.repeat([5000, 120, 0, 1250], [430, 40, 720, 190])
        self.assertEqual(len(trim_word_tail(samples, 1000, 0.186)), 530)

    def test_preserves_pause_before_softer_final_word(self):
        samples = np.repeat([5000, 0, 1250, 0], [200, 420, 180, 150])
        self.assertEqual(len(trim_word_tail(samples, 1000, 0.62)), 860)

    def test_preserves_attached_quiet_ending_and_ambiguous_audio(self):
        for levels, lengths in [
            ([5000, 160], [400, 190]),
            ([5000, 0, 1300], [400, 100, 180]),
            ([5000, 0, 4300], [400, 350, 180]),
            ([5000, 0, 1300], [400, 350, 400]),
            ([0], [300]),
        ]:
            with self.subTest(lengths=lengths):
                samples = np.repeat(levels, lengths)
                np.testing.assert_array_equal(trim_word_tail(samples, 1000), samples)

    def test_missing_final_mark_leaves_original_audio(self):
        marks = [{"word": "en", "start": 0, "end": 0.2}]
        self.assertEqual(trim_expression(b"original", marks, "en effet"), (b"original", marks))

    @patch("api.routes.pronounce.SPEECHIFY_API_KEY", "test")
    @patch("api.routes.pronounce.request_audio", return_value=(b"original", []))
    @patch("api.routes.pronounce.trim_expression", return_value=(b"trimmed", []))
    def test_only_explicit_expression_requests_trim_stream(self, trim, request):
        for headword, expected in [(False, b"original"), (True, b"trimmed")]:
            response = pronounce(PronounceRequest(text="en effet", tgt_lang="fr", headword=headword))
            self.assertEqual(response.body, expected)
        trim.assert_called_once_with(b"original", [], "en effet")


class ArabicPassageTest(unittest.TestCase):
    @patch("api.routes.pronounce.config.ARABIC_BETA", True)
    @patch("api.routes.pronounce.SPEECHIFY_API_KEY", "test")
    @patch("api.routes.pronounce.request_audio")
    def test_passage_preserves_input_and_timings(self, request):
        from api.routes.pronounce import SPEECH_URL

        marks = [{"word": "ذَهَبَ", "start": 0, "end": 0.505}]
        request.return_value = (b"mp3", marks)
        text = "ذَهَبَ سامي إلى السوق."
        result = pronounce(PronounceRequest(text=text, tgt_lang="ar", include_word_timings=True))
        self.assertEqual(result, {"audioContent": "bXAz", "wordTimings": marks})
        request.assert_called_once_with(SPEECH_URL, {
            "input": text, "model": "simba-3.5", "voice_id": "aseel",
            "language": "ar-AE", "output_format": "mp3_24000_64",
        }, None, "")

    @patch("api.routes.pronounce.config.ARABIC_BETA", True)
    @patch("api.routes.pronounce.SPEECHIFY_API_KEY", "test")
    @patch("api.routes.pronounce.request_audio")
    def test_headword_without_reading_cannot_fall_back_to_passage(self, request):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as error:
            pronounce(PronounceRequest(text="كتب", tgt_lang="ar", headword=True))
        self.assertEqual(error.exception.status_code, 422)
        request.assert_not_called()

    @patch("api.routes.pronounce.config.ARABIC_BETA", False)
    def test_passage_is_gated(self):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as error:
            pronounce(PronounceRequest(text="قرأ سامي.", tgt_lang="ar"))
        self.assertEqual(error.exception.status_code, 403)


class StockVoiceTest(unittest.TestCase):
    @patch("api.routes.pronounce.config.JAPANESE_BETA", True)
    @patch("api.routes.pronounce.config.KOREAN_BETA", True)
    @patch("api.routes.pronounce.SPEECHIFY_API_KEY", "test")
    @patch("api.routes.pronounce.request_audio")
    def test_original_words_and_passages(self, request):
        from api.routes.pronounce import SPEECH_URL

        for code, locale, voice, word, passage in [
            ("ja", "ja-JP", "saku", "雨", "今日は雨です。"),
            ("ko", "ko-KR", "da-on", "학교", "학교에 갑니다."),
        ]:
            for text in (word, passage):
                with self.subTest(text=text):
                    request.reset_mock()
                    marks = [{"word": text, "start": 0, "end": 1}]
                    request.return_value = (b"mp3", marks)
                    result = pronounce(PronounceRequest(
                        text=text, tgt_lang=code, headword=text == word,
                        include_word_timings=text == passage,
                    ))
                    request.assert_called_once_with(SPEECH_URL, {
                        "input": text, "model": "simba-3.5", "voice_id": voice,
                        "language": locale, "output_format": "mp3_24000_64",
                    }, None, "")
                    if text == word:
                        self.assertEqual(result.body, b"mp3")
                    else:
                        self.assertEqual(result["wordTimings"], marks)

    @patch("api.routes.pronounce.request_audio")
    def test_disabled_beta_blocks_synthesis(self, request):
        from fastapi import HTTPException

        for code, flag in [("ja", "JAPANESE_BETA"), ("ko", "KOREAN_BETA")]:
            with patch("api.routes.pronounce.config." + flag, False):
                with self.assertRaises(HTTPException) as error:
                    pronounce(PronounceRequest(text="test", tgt_lang=code))
                self.assertEqual(error.exception.status_code, 403)
        request.assert_not_called()
