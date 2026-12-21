import unittest
from unittest.mock import patch

from fastapi import HTTPException

from api import config
from api.routes.arabic import check_arabic_pair
from api.schemas.align import AlignRequest
from api.services import translation_pipeline as pipeline
from api.services.segmenter import get_segmenter
from babeling_nlp.schemas.translate import TranslationResponsePayload


class ArabicBetaTest(unittest.TestCase):
    def test_registration(self):
        with patch.object(config, "ARABIC_BETA", False):
            check_arabic_pair("it", "en")
            with self.assertRaises(HTTPException):
                check_arabic_pair("ar", "en")
        with patch.object(config, "ARABIC_BETA", True):
            for lang in ["en", "es", "de", "fr", "it"]:
                check_arabic_pair(lang, "ar")
                check_arabic_pair("ar", lang)
                check_arabic_pair(lang, "ar", "epub")
                check_arabic_pair("ar", lang, "epub")
            for args in [("ar", "en", "pdf"), ("fr", "ar", "pdf"), ("ar", "ar"), ("ar", "ja")]:
                with self.assertRaises(HTTPException):
                    check_arabic_pair(*args)

    def test_translation_to_worker(self):
        text = "أين الكتاب؟هنا!  قَرَأْتُهُ.\n\nس\u200dلام."
        def translate(request, prompt):
            self.assertIn("Modern Standard Arabic", prompt)
            return TranslationResponsePayload.model_validate({
                "paragraphs": [
                    {"par_id": p.par_id, "sentences": [
                        {"sent_id": s.sent_id, "target": f"Line {s.sent_id}."}
                        for s in p.sentences
                    ]} for p in request.paragraphs
                ]
            })

        with patch.object(pipeline, "translate_segmented", translate):
            result = pipeline.run_translation_pipeline(text, "ar", "it")
        worker = AlignRequest(src_lang="ar", tgt_lang="it",
                              paragraphs=[p.model_dump() for p in result.paragraphs])
        sentences = worker.paragraphs[0].sentences
        self.assertEqual([s.source_gap for s in sentences], ["", "  ", None])
        self.assertEqual(worker.paragraphs[1].sentences[0].source, "س\u200dلام.")
        self.assertIs(get_segmenter("ar"), get_segmenter("ar"))
        self.assertEqual(pipeline._fallback_sentences("أين الكتاب؟هنا!"), ["أين الكتاب؟", "هنا!"])
