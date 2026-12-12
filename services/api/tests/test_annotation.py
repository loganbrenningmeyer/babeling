import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from openai import BadRequestError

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


class ReaderPreviewTest(unittest.IsolatedAsyncioTestCase):
    def test_consensus_checks_each_field_and_each_sense(self):
        from babeling_nlp.define import dictionary_preview

        entry = dict(lemma="port", pos="noun", gloss_lang="en", glosses=["harbor"])
        self.assertEqual(dictionary_preview([entry], "en")["gloss"], "harbor")
        for other in [
            dict(glosses=["harbor"] * 10 + ["connection"]),
            dict(glosses=[]), dict(gloss_lang="fr"),
        ]:
            preview = dictionary_preview([entry, {**entry, **other}], "en")
            self.assertEqual((preview["pos_form"], preview["gloss"]), ("noun", ""))
        preview = dictionary_preview([entry, {**entry, "lemma": "porter", "pos": "verb"}], "en")
        self.assertEqual((preview["lemma"], preview["pos_form"]), ("", ""))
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
        entry = dict(lemma="port", pos="noun", glosses=["harbor"], gloss_lang="en")
        card = dict(definition=dict(form="port", lemma="port", pos_form="noun", pos_lemma="noun",
                                    ipa_form="", ipa_lemma="", gloss="harbor"),
                    usage=dict(explanation="A place for ships.", examples=[]))
        with patch.object(route, "get_definition_candidates", return_value=[entry]) as lookup, \
             patch.object(route, "generate_card", return_value=card) as model:
            result = route.annotate(req, SimpleNamespace(headers={"accept": "application/x-ndjson"}))
            events = result.body_iterator
            preview = json.loads(await anext(events))
            self.assertEqual(preview["preview"]["gloss"], "harbor")
            model.assert_not_called()
            final = json.loads(await anext(events))
            model.assert_called_once()
            lookup.assert_called_once()
            self.assertEqual(final, route.annotate(req, SimpleNamespace(headers={})).model_dump())
