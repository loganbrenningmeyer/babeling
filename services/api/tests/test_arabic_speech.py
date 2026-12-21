import os
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from api import config
from api.routes import pronounce as speech
from api.routes.reader_dictionary import PreviewPage, reader_preview
from api.schemas.pronounce import PronounceRequest
from babeling_nlp import arabic_pronunciation as ar
from babeling_nlp import define
from fastapi import HTTPException


class SpeechTest(unittest.TestCase):
    def setUp(self):
        speech.arabic_clip.cache_clear()
        self.addCleanup(speech.arabic_clip.cache_clear)

    def test_exact_form(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.assertFalse(ar.has_readings(db))
        db.execute("create table ar_reading(form,source_id,vocalized,ipa,kind)")
        db.executemany(
            "insert into ar_reading values (?,?,?,?,?)",
            [
                ("ذهب", 1, "ذَهَبَ", "ða.ha.ba", "canonical"),
                ("ذهب", 2, "ذَهَب", "ða.hab", "canonical"),
                ("كتابي", 3, "كِتَابَيْ", None, "inflected"),
            ],
        )
        self.assertIsNone(ar.reading(db, "ذُهب", 1))
        self.assertIsNone(ar.reading(db, "ذهبت", 1))
        self.assertIsNone(ar.reading(db, "ذهب", 0))
        self.assertIsNone(ar.reading(db, "كتابي", 3))
        self.assertIsNotNone(ar.reading(db, "كِتَابَيْ", 3))
        self.assertEqual(ar.reading(db, "هنا", 0)["guidance"], "plain")
        self.assertIsNone(
            ar.select_reading(
                lambda w, s: ar.reading(db, w, s),
                "ذهب",
                [{"id": "v3:en:1"}, {"id": "v3:en:2"}],
            )
        )

    @patch.object(speech, "request_audio")
    def test_fallback(self, request):
        response = requests.Response()
        response.status_code = 422
        request.side_effect = [
            requests.HTTPError(response=response),
            (b"clip", [{"word": "كَتَبَ"}]),
        ]
        args = ("كتب", 1, "كَتَبَ", "ka.ta.ba", "ar-AE", "aseel", "simba-3.5")
        self.assertEqual(speech.arabic_clip(*args), (b"clip", [{"word": "كتب"}]))
        first, second = [c.args[1] for c in request.call_args_list]
        self.assertEqual(
            first["pronunciations"], [{"text": "كتب", "ipa": "k a t a b a"}]
        )
        self.assertEqual(second["input"], "الكلمة: كَتَبَ.")
        self.assertNotIn("pronunciations", second)
        self.assertEqual(second["voice_id"], "aseel")
        request.side_effect = [None]
        with self.assertRaises(HTTPException) as error:
            speech.arabic_clip("قطار", 2, "قِطَار", "qi.tˤaːr", *args[-3:])
        self.assertEqual(error.exception.status_code, 502)
        self.assertEqual(request.call_args.args[1]["input"], "الكلمة: قِطَار.")

    @patch.object(config, "ARABIC_BETA", False)
    def test_gate(self):
        with self.assertRaises(HTTPException) as error:
            speech.pronounce(
                PronounceRequest(text="ذهب", tgt_lang="ar", arabic_source=1)
            )
        self.assertEqual(error.exception.status_code, 403)

    @patch.object(speech, "SPEECHIFY_API_KEY", "test")
    @patch.object(speech, "request_audio", return_value=(b"audio", []))
    @patch.object(config, "PORTUGUESE_BETA", True)
    def test_partner_audio(self, request):
        for lang, prefix in speech.WORD_PREFIXES.items():
            response = speech.pronounce(PronounceRequest(text="test", tgt_lang=lang))
            self.assertEqual(response.body, b"audio")
            self.assertEqual(request.call_args.args[1]["input"], prefix + "test.")
            self.assertEqual(
                request.call_args.args[1]["voice_id"], speech.SPEECHIFY_VOICES[lang][1]
            )
            speech.pronounce(PronounceRequest(text="A sentence.", tgt_lang=lang))
            self.assertEqual(request.call_args.args[0], speech.SPEECH_URL)

    @unittest.skipUnless(os.getenv("ARABIC_TEST_DB"), "requires Arabic audio release")
    @patch.object(config, "ARABIC_BETA", True)
    @patch.object(speech, "request_audio")
    def test_reader_release(self, request):
        db_path = patch.object(define, "DB_PATH", Path(os.environ["ARABIC_TEST_DB"]))
        db_path.start()
        self.addCleanup(db_path.stop)

        def card(word, gloss, lang="en"):
            page = PreviewPage(
                study={"words": [word], "spaces": [""]},
                translation={"words": [gloss], "spaces": [""]},
                links={0: [0]},
                groups={},
            )
            return reader_preview(page, "ar", lang)["words"][0]

        for word, gloss, lang, expected in [
            ("كتب", "wrote", "en", "كَتَبَ"),
            ("كتب", "books", "en", "كُتُب"),
            ("ذهب", "oro", "es", "ذَهَب"),
            ("ذهب", "Gold", "de", "ذَهَب"),
            ("ذهب", "or", "fr", "ذَهَبٌ"),
            ("نار", "fuoco", "it", "نَار"),
        ]:
            with self.subTest(gloss=gloss):
                self.assertEqual(
                    card(word, gloss, lang)["pronunciation"]["vocalized"], expected
                )
        train = card("قطار", "train")
        self.assertEqual(train["ipa"], "qi.tˤaːr")
        self.assertEqual(train["pronunciation"]["guidance"], "vowels")
        self.assertIsNone(card("كتابي", "book")["pronunciation"])
        request.side_effect = lambda url, payload, *args: (
            payload["pronunciations"][0]["ipa"].encode(),
            [],
        )
        for order in [("went", "gold"), ("gold", "went")]:
            speech.arabic_clip.cache_clear()
            request.reset_mock()
            for gloss in order + order:
                sound = card("ذهب", gloss)["pronunciation"]
                req = PronounceRequest(
                    text="ذهب", tgt_lang="ar", arabic_source=sound["source"]
                )
                self.assertEqual(
                    speech.arabic_word(req)[0],
                    ("ð a h a b a" if gloss == "went" else "ð a h a b").encode(),
                )
            self.assertEqual(request.call_count, 2)
        with self.assertRaises(HTTPException) as error:
            speech.arabic_word(
                PronounceRequest(
                    text="ذهب سامي", tgt_lang="ar", arabic_source=sound["source"]
                )
            )
        self.assertEqual(error.exception.status_code, 422)
