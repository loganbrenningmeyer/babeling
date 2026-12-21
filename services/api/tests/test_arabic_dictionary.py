"""Run the reader integration against an explicit local beta artifact."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from babeling_nlp import arabic_lookup, define


class ArabicLookup(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(
            list(arabic_lookup.keys("الْكِتَابُ")), ["الْكِتَابُ", "الكتاب", "كتاب"]
        )
        self.assertIn("كتاب", list(arabic_lookup.stems("كتابها")))
        self.assertIn("أخت", list(arabic_lookup.stems("لأخته")))
        self.assertEqual(list(arabic_lookup.stems("New York")), [])

    @unittest.skipUnless(os.getenv("ARABIC_TEST_DB"), "requires local Arabic build")
    def test_saved_vocabulary_reading_uses_aligned_reference(self):
        from api import config
        from api.routes.reader_dictionary import PreviewPage, reader_preview

        with (
            patch.object(define, "DB_PATH", Path(os.environ["ARABIC_TEST_DB"])),
            patch.object(config, "ARABIC_BETA", True),
        ):
            for ref, expected in [("wrote", "كَتَبَ"), ("books", "كُتُب")]:
                page = PreviewPage(
                    study={"words": ["كتب"], "spaces": [""]},
                    translation={"words": [ref], "spaces": [""]},
                    links={0: [0]},
                    groups={},
                )
                result = reader_preview(page, "ar", "en")["words"][0]
                self.assertEqual(result["pronunciation"]["vocalized"], expected)

    @unittest.skipUnless(os.getenv("ARABIC_TEST_DB"), "requires local Arabic build")
    def test_live_passages(self):
        from api import config
        from api.routes.arabic_demo import sample_cards

        with (
            patch.object(define, "DB_PATH", Path(os.environ["ARABIC_TEST_DB"])),
            patch.object(config, "ARABIC_BETA", True),
        ):
            results = sample_cards("market")["ar"]["words"]
            self.assertIn("to go", results[0]["meanings"][0]["gloss"])
            self.assertEqual(results[13]["meanings"][0]["gloss"], "gold")
            train = sample_cards("sample")["ar"]["words"]
            self.assertEqual(train[9]["meanings"][0]["gloss"], "book")
            garden = sample_cards("garden")
            self.assertTrue(
                any(
                    entry and entry["meanings"][0]["gloss"] == "كِتَاب"
                    for entry in garden["en"]["words"].values()
                )
            )

    @unittest.skipUnless(os.getenv("ARABIC_TEST_DB"), "requires local Arabic build")
    def test_explain_supplies_only_matching_dictionary_editions(self):
        from types import SimpleNamespace
        from fastapi import HTTPException
        from api import config
        from api.routes.annotate import annotate
        from api.schemas.annotate import AnnotateRequest

        def pane(word):
            return dict(words=[word], spaces=[""], sent_ids=[0], par_ids=[0])

        request = SimpleNamespace(headers={})
        with (
            patch.object(define, "DB_PATH", Path(os.environ["ARABIC_TEST_DB"])),
            patch("api.routes.annotate.generate_card") as generate,
        ):
            for reference, source, study, word in [
                ("en", "gold", "ar", "ذهب"), ("ar", "كتاب", "en", "book")
            ]:
                payload = AnnotateRequest(
                    src_lang=reference, tgt_lang=study, src=pane(source), tgt=pane(word),
                    tgt_idx=0, tgt_to_src={0: [0]}, dictionary_first=True,
                )
                with patch.object(config, "ARABIC_BETA", False), self.assertRaises(HTTPException) as error:
                    annotate(payload, request)
                self.assertEqual(error.exception.status_code, 403)
                generate.return_value = dict(
                    definition=dict(form=word, lemma=word, pos_form="noun", pos_lemma="noun",
                                    gloss=source, ipa_form="", ipa_lemma=""),
                    usage=dict(explanation=source, examples=[]),
                )
                with patch.object(config, "ARABIC_BETA", True):
                    self.assertEqual(annotate(payload, request).definition.form, word)
                candidates = generate.call_args.kwargs["candidates"]
                self.assertEqual({c["gloss_lang"] for c in candidates}, {reference})
