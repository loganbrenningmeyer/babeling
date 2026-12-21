import unittest
from unittest.mock import patch

from api import config
from api.services import translation_pipeline as pipeline
from babeling_nlp.french_dialogue import quotation_issue, translation_copy
from babeling_nlp.luna_translation import InvalidTranslationPayload, request_body
from babeling_nlp.schemas.translate import (
    TranslationRequestPayload,
    TranslationResponsePayload,
)


def request(*parts):
    return TranslationRequestPayload.model_validate(
        {
            "paragraphs": [
                {
                    "par_id": 1,
                    "sentences": [
                        {"sent_id": i + 3, "source": v} for i, v in enumerate(parts)
                    ],
                }
            ]
        }
    )


def response(text):
    return TranslationResponsePayload.model_validate(
        {"paragraphs": [{"par_id": 1, "sentences": [{"sent_id": 3, "target": text}]}]}
    )


class FrenchDialogue(unittest.TestCase):
    def test_slots(self):
        for before, after in [
            (
                ["« Où ?", "demanda-t-elle.", "Ici ? »"],
                ["« Où ?»", "demanda-t-elle.", "«Ici ? »"],
            ),
            (
                ["« Ce soir, ajouta Marie, nous partirons. »"],
                ["« Ce soir», ajouta Marie, «nous partirons. »"],
            ),
            (
                ["«Attention ! cria Jean.", "Écoutez !»"],
                ["«Attention !» cria Jean.", "«Écoutez !»"],
            ),
            (["«Bon, se dit-il, je pars.»"], ["«Bon», se dit-il, «je pars.»"]),
            (["«Ah! s’écria-t-il, enfin!»"], ["«Ah!» s’écria-t-il, «enfin!»"]),
        ]:
            original = request(*before)
            initial = request_body(original, "test")
            for lang in ["en", "de", "it"]:
                copy = translation_copy(original, "fr", lang)
                self.assertEqual(copy, request(*after))
                self.assertIs(translation_copy(copy, "fr", lang), copy)
                self.assertEqual(request_body(original, "test"), initial)

    def test_pass_through(self):
        for text in [
            "« Elle a dit non. Pourquoi ? »",
            "« Qui est là ? Je vous entends. »",
            "« Pourquoi ? » demanda Paul.",
            "« Je viens, dit Paul. »",
            "Il dit : « Maintenant, dit Luc, partez. »",
            "« Bonjour, dit Luc. « Salut ! » »",
            "« A, dit-il, B, dit-elle, C. »",
            "« Bonjour, dit-il. -- Sortons. »",
            "« Bonjour, dit-il. — Sortons. »",
            "« Maintenant, dit le vent, nous partons. »",
            "« Bonjour, dit-il. Sortons.",
            "« Bonjour, dit-il. " + ("A" * 2050) + " »",
        ]:
            original = request(text)
            self.assertIs(translation_copy(original, "fr", "it"), original, text)
        original = request("« Salut, dit Luc. Viens ! »")
        for s, t in [
            ("it", "en"),
            ("en", "de"),
            ("fr", "es"),
            ("fr", "ar"),
            ("de", "fr"),
        ]:
            self.assertIs(translation_copy(original, s, t), original)

    def test_quote_detection(self):
        r = request("« Salut, dit Luc. Viens ! »")
        m = translation_copy(r, "fr", "de")
        for text in [
            "„Hallo“, sagte Luc. „Komm!“",
            "»Hallo«, sagte Luc. »Komm!«",
            "“Hello,” Luc said. “Come!”",
        ]:
            self.assertIsNone(quotation_issue(r, m, response(text)))
        self.assertIsNone(
            quotation_issue(r, m, response('“Buy a 12" ruler,” said Luc. “Hurry!”'))
        )
        broken = response("Ciao», disse Luc. «Vieni!»")
        self.assertIsNone(quotation_issue(r, r, broken))
        self.assertIn("p2", quotation_issue(r, m, broken))
        self.assertIn(
            "p2", quotation_issue(r, m, response("«Ciao, disse Luc. «Vieni!"))
        )

    def test_mixed_page(self):
        r = request("« Bonjour, dit Luc. Entrez ! »")
        untouched = request("« Par ici ! »").paragraphs[0]
        untouched.par_id = 2
        r.paragraphs.append(untouched)
        m = translation_copy(r, "fr", "en")
        self.assertIs(m.paragraphs[1], untouched)
        out = response("“Hello,” said Luc. “Come in!”")
        out.paragraphs.append(response("“Unrelated line").paragraphs[0])
        self.assertIsNone(quotation_issue(r, m, out))

    def test_runtime(self):
        original = request("« Salut, dit Luc. Viens ! »")
        expected = translation_copy(original, "fr", "it")
        good = response("«Ciao», disse Luc. «Vieni!»")
        broken = response("Ciao», disse Luc. «Vieni!»")
        for enabled, results, calls in [
            (False, [good], [original]),
            (True, [good], [expected]),
            (True, [broken, good], [expected, expected]),
            (True, [InvalidTranslationPayload("invalid"), good], [expected, original]),
            (True, [broken, broken], [expected, expected]),
        ]:
            with (
                patch.object(config, "FRENCH_DIALOGUE", enabled),
                patch.object(
                    pipeline, "build_translation_request", return_value=original
                ),
                patch.object(pipeline, "load_prompt", return_value="test"),
                patch.object(
                    pipeline, "translate_segmented", side_effect=results
                ) as mocked,
            ):
                if results[-1] is broken:
                    with self.assertRaises(pipeline.TranslationFailedError):
                        pipeline.run_translation_pipeline("source", "fr", "it")
                else:
                    page = pipeline.run_translation_pipeline("source", "fr", "it")
                    self.assertEqual(
                        page.paragraphs[0].sentences[0].source,
                        "« Salut, dit Luc. Viens ! »",
                    )
                self.assertEqual([c.args[0] for c in mocked.call_args_list], calls)
