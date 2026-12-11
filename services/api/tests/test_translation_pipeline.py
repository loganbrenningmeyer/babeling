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

    def test_exact_duplicate_retries_both_reported_book_passages(self):
        cases = [
            (
                "Winnie the Pooh", "fr",
                ('"Just lumping along," said Christopher Robin.', '"I don\'t think it saw me ."'),
                ("« Il avançait en se dandinant, dit Jean-Christophe Robin.", "Je ne crois pas qu’il m’ait vu. »"),
            ),
            (
                "The Little Prince", "es",
                ("‘How intriguing!", "Are there any chickens?’"),
                ("—¡Qué interesante!", "¿Hay gallinas?"),
            ),
        ]
        for book, language, sources, targets in cases:
            with self.subTest(book=book):
                for sentence, source in zip(self.request.paragraphs[1].sentences, sources):
                    sentence.source = source
                corrected = {"p1s1": "Titre", "p2s1": targets[0], "p2s2": targets[1]}
                duplicate = corrected | {"p2s1": " ".join(targets)}
                self.generate.reset_mock()
                self.generate.side_effect = [self.reply(json.dumps(row)) for row in (duplicate, corrected)]

                with self.assertLogs(pipeline.logger, level="WARNING"):
                    result = pipeline.run_translation_pipeline("\n\n".join(sources), "en", language)

                first, retry = [call.kwargs for call in self.generate.call_args_list]
                self.assertEqual(first["input"], retry["input"])
                self.assertIn("paragraph 2, translation 1 ends with the full text of translation 2", retry["instructions"])
                self.assertEqual([sentence.target for sentence in result.paragraphs[1].sentences], list(targets))

    def test_preserves_intentional_repetition_and_limits_exact_match(self):
        cases = [
            ("He said it loudly. I meant every word.", "I meant every word.",
             "Il l’a dit fort. Je pensais chaque mot.", "« Je pensais chaque mot. »"),
            ("She agreed reluctantly.", "She agreed.", "Elle hésita. Oui.", "Oui."),
            ("He spoke.", "I meant every word.",
             "Il parla. Je pensais ce que je disais.", "Je pensais chaque mot."),
            ("He said the words himself.", "I meant every word.",
             "Je pensais chaque mot.", "Je pensais chaque mot."),
        ]
        for first_source, second_source, first_target, second_target in cases:
            with self.subTest(first_source=first_source):
                self.request.paragraphs[1].sentences[0].source = first_source
                self.request.paragraphs[1].sentences[1].source = second_source
                self.generate.reset_mock()
                self.generate.return_value = self.reply(json.dumps(
                    self.keyed | {"p2s1": first_target, "p2s2": second_target}
                ))
                result = self.translate()
                self.assertEqual(result.paragraphs[1].sentences[0].target, first_target)
                self.generate.assert_called_once()

    def test_unusable_replies_stop_after_one_retry(self):
        replies = [
            json.dumps(self.keyed | {"extra": "unexpected"}),
            json.dumps(self.keyed | {"p2s2": " "}),
            json.dumps(self.keyed | {"p2s2": 2}),
            '{"p1s1":"duplicate",' + json.dumps(self.keyed)[1:],
            json.dumps(self.keyed | {"p2s1": "Une ligne. « Une autre ligne ! »"}),
            "null", "broken JSON",
        ]
        for text in replies:
            with self.subTest(text=text):
                self.generate.reset_mock()
                self.generate.return_value = self.reply(text)
                with self.assertLogs(pipeline.logger), self.assertRaises(pipeline.TranslationFailedError):
                    self.translate()
                self.assertEqual(self.generate.call_count, 2)

    def test_numeric_citations_stay_with_their_clause(self):
        pieces = ["Nichol et al.", "[", "59] discuss weights", "[", "1].", "Other work", "[2, 3] agrees."]
        text = "Nichol et al. [59] discuss weights [1]. Other work [2, 3] agrees."
        segmenter = SimpleNamespace(split_sents=lambda _: pieces)
        self.assertEqual(pipeline._citation_sentences(text, segmenter), [
            "Nichol et al. [59] discuss weights [1].", "Other work [2, 3] agrees."
        ])

    def test_borrowing_citation_from_following_sentence_triggers_retry(self):
        self.request.paragraphs[1].sentences[1].source = "Another line [12]."
        corrected = self.keyed | {"p2s2": "Une autre ligne [12]."}
        spill = corrected | {"p2s1": "Une ligne. Voici la suite [12]."}
        self.generate.side_effect = [self.reply(json.dumps(row)) for row in (spill, corrected)]
        with self.assertLogs(pipeline.logger):
            self.assertEqual(self.translate().paragraphs[1].sentences[0].target, "Une ligne.")
        self.assertIn("extra citation [12]", self.generate.call_args.kwargs["instructions"])
