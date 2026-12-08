import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from api.services import annotation
from babeling_nlp import luna_annotation


class CardTest(unittest.TestCase):
    def setUp(self):
        self.kwargs = dict(candidates=[{"lemma": "read", "pos": "verb"}], tgt_word="reads",
                           src_marked_sent="Lei legge.", tgt_marked_sent="She reads.")
        self.payload = dict(lemma="read", pos_lemma="verb", pos_form="verb", gloss="leggere",
                            ipa_form="/riːdz/", ipa_lemma="/riːd/", explanation="Legge.",
                            examples=[{"en": "She **reads**.", "it": "Lei **legge**."}] * 2)

    @patch.object(luna_annotation, "reader_card", side_effect=lambda data, *_: data)
    @patch.object(luna_annotation, "client")
    def test_reference_language_card(self, client, _):
        create = client.return_value.responses.create
        create.return_value = SimpleNamespace(status="completed", output_text=json.dumps(self.payload))
        card = annotation.generate_card("it", "en", **self.kwargs)
        args = create.call_args.kwargs
        self.assertEqual((args["model"], args["reasoning"]["effort"]), ("gpt-6-luna", "low"))
        self.assertIn("including repeated words", args["instructions"])
        self.assertIn("`explanation` MUST be in Italian", args["instructions"])
        self.assertIn("`gloss` MUST be in Italian", args["instructions"])
        schema = args["text"]["format"]["schema"]
        self.assertEqual(schema["$defs"]["ExplainExample"]["required"], ["en", "it"])
        self.assertEqual(schema["properties"]["pos_lemma"]["enum"], ["verb"])
        self.assertEqual(card["examples"][0], {"source": "Lei **legge**.", "target": "She **reads**."})

    @patch.object(annotation, "get_gemini")
    @patch.object(luna_annotation, "client")
    def test_invalid_response_recovers_with_original_reader_contract(self, client, fallback):
        create = client.return_value.responses.create
        for status, output in [("incomplete", ""), ("completed", "{"), ("completed", '{"examples":[]}')]:
            with self.subTest(status=status, output=output):
                create.return_value = SimpleNamespace(status=status, output_text=output)
                result = annotation.generate_card("it", "en", **self.kwargs)
                self.assertIs(result, fallback.return_value.annotate.return_value)
                fallback.return_value.annotate.assert_called_with(tgt_lang="en", **self.kwargs)
