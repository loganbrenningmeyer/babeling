import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from openai import BadRequestError

from api.services import annotation
from babeling_nlp import luna_annotation


class CardTest(unittest.TestCase):
    def test_dictionary_first_prompt_is_opt_in(self):
        original = annotation._instructions("en", "fr", "en", "fr")
        demo = annotation._instructions("en", "fr", "en", "fr", True)
        self.assertNotIn("DICTIONARY-FIRST READER", original)
        self.assertIn("DICTIONARY-FIRST READER", demo)
        self.assertIn("Keep the short general gloss", demo)
        self.assertIn("English", demo)
        self.assertEqual(original, annotation._instructions("en", "fr", "en", "fr"))

    def setUp(self):
        self.kwargs = dict(candidates=[{"lemma": "read", "pos": "verb"}], tgt_word="reads",
                           src_marked_sent="Lei legge.", tgt_marked_sent="She reads.")
        self.payload = dict(sense_id="", lemma="read", pos_lemma="verb", pos_form="verb", gloss="leggere",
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
        self.assertNotIn("enum", schema["properties"]["pos_lemma"])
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


    @patch.object(annotation, "get_gemini")
    @patch.object(luna_annotation, "client")
    def test_only_invalid_response_uses_fallback_on_bad_request(self, client, fallback):
        response = httpx.Response(400, request=httpx.Request("POST", "https://example.com"),
                                  headers={"x-request-id": "req_test"})
        create = client.return_value.responses.create
        create.side_effect = BadRequestError("Request blocked.", response=response,
                                             body={"code": "invalid_response"})
        with self.assertLogs(annotation.__name__, level="WARNING") as logs:
            card = annotation.generate_card("it", "en", **self.kwargs)
        self.assertIn("req_test", logs.output[0])
        self.assertIs(card, fallback.return_value.annotate.return_value)
        fallback.return_value.annotate.assert_called_once_with(tgt_lang="en", **self.kwargs)

        create.side_effect = BadRequestError("Bad schema", response=response,
                                             body={"code": "invalid_json_schema"})
        with self.assertRaises(BadRequestError):
            annotation.generate_card("it", "en", **self.kwargs)
        fallback.assert_called_once_with("it", "en")


    @patch.object(luna_annotation, "reader_card", side_effect=lambda data, *_: {"definition": data})
    @patch.object(luna_annotation, "client")
    def test_stream_only_publishes_closed_fields_before_completion(self, client, _):
        self.payload["gloss"] = 'leggere "un libro"'
        self.payload["explanation"] = "Legge perché…"
        text = json.dumps(self.payload)
        events = [SimpleNamespace(type="response.output_text.delta", delta=c) for c in text]
        response = SimpleNamespace(status="completed", output_text=text)
        events.append(SimpleNamespace(type="response.completed", response=response))
        create = client.return_value.responses.create
        create.return_value.__enter__.return_value = iter(events)
        definition, usage, first, second, final = annotation.card_events("it", "en", **self.kwargs)
        create.assert_called_once()
        self.assertTrue(create.call_args.kwargs["stream"])
        self.assertEqual(definition["preview"]["gloss"], self.payload["gloss"])
        self.assertNotIn("usage", definition)
        self.assertEqual(usage["usage"], {"explanation": self.payload["explanation"], "examples": []})
        self.assertEqual(first["usage"]["examples"], [{"source": "Lei **legge**.", "target": "She **reads**."}])
        self.assertEqual(second["usage"]["examples"], final["definition"]["examples"])
        self.assertNotIn("preview", final)

    @patch.object(annotation, "get_gemini")
    @patch.object(luna_annotation, "client")
    def test_incomplete_stream_falls_back_without_committing_preview(self, client, fallback):
        create = client.return_value.responses.create
        create.return_value.__enter__.return_value = iter([
            SimpleNamespace(type="response.output_text.delta", delta=json.dumps(self.payload).split(', "ipa')[0]),
            SimpleNamespace(type="response.incomplete"),
        ])
        preview, final = annotation.card_events("it", "en", **self.kwargs)
        self.assertIn("preview", preview)
        self.assertIs(final, fallback.return_value.annotate.return_value)
        fallback.return_value.annotate.assert_called_once()


class ReaderPreviewTest(unittest.IsolatedAsyncioTestCase):
    def test_consensus_checks_each_field_and_each_sense(self):
        from babeling_nlp.define import dictionary_preview

        entry = dict(lemma="port", pos="noun", gloss_lang="en", senses=[dict(id="en:1:0", gloss="harbor")])
        self.assertEqual(dictionary_preview([entry], "en")["gloss"], "")
        preview = dictionary_preview([entry, {**entry, "lemma": "porter", "pos": "verb"}], "en")
        self.assertIsNone(preview)
        self.assertIsNone(dictionary_preview([], "en"))

    def test_split_construction_keeps_one_lookup_word(self):
        from api.routes import annotate as route
        from api.schemas.annotate import AnnotateRequest

        def pane(words, spaces):
            return dict(words=words, spaces=spaces, sent_ids=[0] * len(words), par_ids=[0] * len(words))

        req = AnnotateRequest(src=pane(["nothing"], [""]), src_lang="en", tgt_lang="fr",
                              tgt=pane(["Il", "n’", "y", "avait", "rien"], [" ", "", " ", " ", ""]),
                              tgt_idx=4, partner_ids=[1, 4], tgt_to_src={1: [0], 4: [0]})
        with patch.object(route, "get_definition_candidates", return_value=[]) as lookup, \
             patch.object(route, "generate_card", side_effect=RuntimeError("stop before generation")) as model:
            with self.assertRaisesRegex(RuntimeError, "stop before generation"):
                route.annotate(req, SimpleNamespace(headers={}))
        lookup.assert_called_once_with("rien", "fr", max_senses=10)
        self.assertEqual(model.call_args.kwargs["tgt_marked_sent"],
                         "Il <PARTNER>n’</PARTNER>y avait <TARGET>rien</TARGET>")
        self.assertEqual(model.call_args.kwargs["src_marked_sent"], "<SOURCE>nothing</SOURCE>")
        self.assertIn("<PARTNER>", annotation._instructions("en", "fr", "en", "fr"))

    async def test_reader_receives_preview_before_model_and_final_matches_json(self):
        from api.routes import annotate as route
        from api.schemas.annotate import AnnotateRequest

        pane = dict(words=["port"], spaces=[""], sent_ids=[0], par_ids=[0])
        req = AnnotateRequest(src=pane, tgt=pane, tgt_idx=0, tgt_to_src={0: [0]}, src_lang="en", tgt_lang="fr")
        entry = dict(lemma="port", pos="noun", senses=[dict(id="en:1:0", gloss="harbor")], gloss_lang="en")
        card = dict(definition=dict(form="port", lemma="port", pos_form="noun", pos_lemma="noun",
                                    ipa_form="", ipa_lemma="", gloss="harbor"),
                    usage=dict(explanation="A place for ships.", examples=[]))
        with patch.object(route, "get_definition_candidates", return_value=[entry]) as lookup, \
             patch.object(route, "generate_card", return_value=card), \
             patch.object(route, "card_events", return_value=iter([card])) as model:
            result = route.annotate(req, SimpleNamespace(headers={"accept": "application/x-ndjson"}))
            events = result.body_iterator
            preview = json.loads(await anext(events))
            self.assertEqual(preview["preview"]["gloss"], "")
            model.assert_not_called()
            final = json.loads(await anext(events))
            model.assert_called_once()
            lookup.assert_called_once()
            self.assertEqual(final, route.annotate(req, SimpleNamespace(headers={})).model_dump())
