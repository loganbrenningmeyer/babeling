"""Lock the reader and voice contract independently of generated data."""

import itertools
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from api import config
from api.languages_generated import SPEECH_MODELS, WORD_PREFIXES, SEGMENTERS
from api.routes.reading_languages import check_pair


class LanguageContract(unittest.TestCase):
    def test_pair_permissions(self):
        flags = {
            "ja": "JAPANESE_BETA",
            "ko": "KOREAN_BETA",
            "ar": "ARABIC_BETA",
            "pt": "PORTUGUESE_BETA",
        }
        base = {"en", "es", "fr", "de", "it"}
        languages = base | set(flags)
        self.assertEqual(set(config.LANGS), languages)
        self.assertEqual(set(SEGMENTERS), languages)
        for switches in itertools.product([False, True], repeat=len(flags)):
            active = dict(zip(flags, switches))
            with patch.multiple(config, **{flags[k]: v for k, v in active.items()}):
                for a, b in itertools.permutations(languages, 2):
                    for kind in ("txt", "epub", "pdf"):
                        # A disabled source takes precedence over file validation.
                        status = None
                        for code in (a, b):
                            if code in flags:
                                status = (
                                    403
                                    if not active[code]
                                    else 422 if kind == "pdf" else None
                                )
                                if status:
                                    break
                        with self.subTest(active=active, pair=(a, b), kind=kind):
                            if status is None:
                                check_pair(a, b, kind)
                            else:
                                with self.assertRaises(HTTPException) as caught:
                                    check_pair(a, b, kind)
                                self.assertEqual(caught.exception.status_code, status)

    def test_speech(self):
        self.assertEqual(
            config.SPEECHIFY_VOICES,
            {
                "en": ("en-US", "geffen_32"),
                "fr": ("fr-FR", "isabelle-agent"),
                "es": ("es-ES", "vega"),
                "it": ("it-IT", "benedetta-agent"),
                "de": ("de-DE", "henrik-agent"),
                "ar": ("ar-AE", "aseel"),
                "ko": ("ko-KR", "da-on"),
                "ja": ("ja-JP", "saku"),
                "pt": ("pt-BR", "bruna"),
            },
        )
        self.assertEqual(
            WORD_PREFIXES,
            {
                "en": "The word: ",
                "fr": "Le mot : ",
                "es": "La palabra: ",
                "de": "Das Wort: ",
                "it": "La parola: ",
                "pt": "A palavra: ",
            },
        )
        for code in config.LANGS:
            self.assertEqual(
                SPEECH_MODELS[code],
                "simba-3.0" if code in WORD_PREFIXES else "simba-3.5",
            )
