import unittest
from types import SimpleNamespace
from unittest.mock import patch

from api.services import translation_pipeline as pipeline
from babeling_nlp.gemini_api import GeminiAPI
from babeling_nlp.schemas.translate import TranslationRequestPayload, TranslationResponsePayload


class TranslationPipelineTest(unittest.TestCase):
    def setUp(self):
        self.source = "A heading\n\nA wrapped\nline. Another line."
        self.request = TranslationRequestPayload.model_validate({"paragraphs": [
            {"par_id": 0, "sentences": [{"sent_id": 0, "source": "A heading"}]},
            {"par_id": 1, "sentences": [
                {"sent_id": 0, "source": "A wrapped\nline."}, {"sent_id": 1, "source": "Another line."},
            ]},
        ]})
        self.valid = TranslationResponsePayload.model_validate({"paragraphs": [
            {"par_id": 0, "sentences": [{"sent_id": 0, "target": "Un titre"}]},
            {"par_id": 1, "sentences": [
                {"sent_id": 0, "target": "Une ligne."}, {"sent_id": 1, "target": "Une autre ligne."},
            ]},
        ]})
        with patch("babeling_nlp.gemini_api.genai.Client"):
            gemini = GeminiAPI("Translate each record.", "")
        self.generate = gemini.client.models.generate_content
        for name, value in [("get_gemini", gemini), ("build_translation_request", self.request)]:
            replacement = patch.object(pipeline, name, return_value=value)
            replacement.start()
            self.addCleanup(replacement.stop)

    def translate(self):
        return pipeline.run_translation_pipeline(self.source, "en", "fr")

    def test_valid_response_needs_one_call(self):
        self.generate.return_value = SimpleNamespace(parsed=None, text=self.valid.model_dump_json())
        self.assertEqual(self.translate().target_text, "Un titre\n\nUne ligne. Une autre ligne.")
        self.generate.assert_called_once()

    def test_missing_sentence_retries_whole_page_with_feedback(self):
        missing = self.valid.model_copy(deep=True)
        missing.paragraphs[1].sentences.pop(0)
        self.generate.side_effect = [SimpleNamespace(parsed=missing), SimpleNamespace(parsed=self.valid)]
        with self.assertLogs(pipeline.logger, level="WARNING"):
            result = self.translate()
        first, retry = [call.kwargs for call in self.generate.call_args_list]
        self.assertEqual(first["contents"], retry["contents"])
        self.assertIn("Paragraph 1 expected sentence IDs [0, 1], received [1]", retry["config"].system_instruction)
        sentence = result.paragraphs[1].sentences[0]
        self.assertEqual((sentence.sent_id, sentence.source, sentence.target), (0, "A wrapped\nline.", "Une ligne."))

    def test_unusable_replies_stop_after_one_retry(self):
        wrong_order = self.valid.model_copy(deep=True)
        wrong_order.paragraphs.reverse()
        duplicate = self.valid.model_copy(deep=True)
        duplicate.paragraphs[1].sentences[1].sent_id = 0
        blank = self.valid.model_copy(deep=True)
        blank.paragraphs[1].sentences[1].target = " "
        for reply in (wrong_order, duplicate, blank, None, "broken JSON"):
            with self.subTest(reply=reply):
                self.generate.reset_mock()
                self.generate.return_value = (
                    SimpleNamespace(parsed=reply) if isinstance(reply, TranslationResponsePayload)
                    else SimpleNamespace(parsed=None, text=reply)
                )
                with self.assertLogs(pipeline.logger), self.assertRaises(pipeline.TranslationFailedError):
                    self.translate()
                self.assertEqual(self.generate.call_count, 2)
