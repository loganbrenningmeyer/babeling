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
