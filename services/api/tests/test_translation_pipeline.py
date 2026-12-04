import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from api.services import translation_pipeline as pipeline
from babeling_nlp import luna_translation
from babeling_nlp.schemas.translate import TranslationRequestPayload


class TranslationPipelineTest(unittest.TestCase):
    def setUp(self):
        self.source = "A heading\n\nA wrapped\nline. Another line."
        self.request = TranslationRequestPayload.model_validate({"paragraphs": [
            {"par_id": 0, "sentences": [{"sent_id": 0, "source": "A heading"}]},
            {"par_id": 1, "sentences": [
                {"sent_id": 0, "source": "A wrapped\nline."}, {"sent_id": 1, "source": "Another line."},
            ]},
        ]})
        mock_client = patch.object(luna_translation, "client")
        self.generate = mock_client.start().return_value.responses.create
        self.addCleanup(mock_client.stop)
        for name, value in [("load_prompt", "Translate the passage."), ("build_translation_request", self.request)]:
            replacement = patch.object(pipeline, name, return_value=value)
            replacement.start()
            self.addCleanup(replacement.stop)
        self.keyed = {"p2s2": "Une autre ligne.", "p1s1": "Un titre", "p2s1": "Une ligne."}

    def reply(self, text):
        body = {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": text}
        ]}]}
        return SimpleNamespace(model_dump=lambda **_: body)

    def translate(self):
        return pipeline.run_translation_pipeline(self.source, "en", "fr")

    def test_valid_response_needs_one_call(self):
        self.generate.return_value = self.reply(json.dumps(self.keyed))
        self.assertEqual(self.translate().target_text, "Un titre\n\nUne ligne. Une autre ligne.")
        self.generate.assert_called_once()

    def test_missing_sentence_retries_whole_page_with_feedback(self):
        self.generate.side_effect = [self.reply("{}"), self.reply(json.dumps(self.keyed))]
        with self.assertLogs(pipeline.logger, level="WARNING"):
            result = self.translate()
        first, retry = [call.kwargs for call in self.generate.call_args_list]
        self.assertEqual(first["input"], retry["input"])
        self.assertIn("exactly the supplied sentence keys", retry["instructions"])
        sentence = result.paragraphs[1].sentences[0]
        self.assertEqual((sentence.sent_id, sentence.source, sentence.target), (0, "A wrapped\nline.", "Une ligne."))

    def test_unusable_replies_stop_after_one_retry(self):
        replies = [
            json.dumps(self.keyed | {"extra": "unexpected"}),
            json.dumps(self.keyed | {"p2s2": " "}),
            json.dumps(self.keyed | {"p2s2": 2}),
            '{"p1s1":"duplicate",' + json.dumps(self.keyed)[1:],
            "null", "broken JSON",
        ]
        for text in replies:
            with self.subTest(text=text):
                self.generate.reset_mock()
                self.generate.return_value = self.reply(text)
                with self.assertLogs(pipeline.logger), self.assertRaises(pipeline.TranslationFailedError):
                    self.translate()
                self.assertEqual(self.generate.call_count, 2)
