import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from api import config
from api.routes.reading_languages import check_pair
from api.routes.reader_dictionary import PreviewPage, reader_preview
from api.services.segmenter import get_segmenter
from api.services import translation_pipeline as pipeline
from api.schemas.align import AlignRequest
from babeling_nlp import define, japanese_lookup
from babeling_nlp.schemas.translate import TranslationResponsePayload

PARTNERS = {
    "en": ("book", "The cat is sleeping.", "I read a book."),
    "fr": ("livre", "Le chat dort.", "J’ai lu un livre."),
    "de": ("Buch", "Die Katze schläft.", "Ich las ein Buch."),
    "it": ("libro", "Il gatto dorme.", "Ho letto un libro."),
    "es": ("libro", "El gato duerme.", "Leí un libro."),
    "ko": ("책", "고양이가 자고 있다.", "책을 읽었다."),
    "ar": ("كتاب", "تنام القطة.", "قرأت كتابًا."),
}


class Japanese(unittest.TestCase):
    def setUp(self):
        self.seg = get_segmenter("ja")
        self.enterContext(
            patch.multiple(
                config, JAPANESE_BETA=True, KOREAN_BETA=True, ARABIC_BETA=True
            )
        )

    def test_gates(self):
        for lang in PARTNERS:
            for pair in (("ja", lang), (lang, "ja")):
                for kind in ("txt", "epub"):
                    check_pair(*pair, kind)
                with self.assertRaises(HTTPException):
                    check_pair(*pair, "pdf")
                with patch.object(config, "JAPANESE_BETA", False), self.assertRaises(
                    HTTPException
                ):
                    check_pair(*pair)
        for other in ("ja", "zh"):
            with self.assertRaises(HTTPException):
                check_pair("ja", other)

    def test_text(self):
        for sentences in [
            ["「本当？」と彼は聞いた。", "答えはない。"],
            ["「行く？」", "「はい！」"],
            ["価格は3.14ドル。", "2026年12月21日です。"],
            ["A. Smith は来た。", "G.D.P.の話だ。"],
            ["私は猫が好きです！", "本当？"],
            ["東京　東京\t東京。", "猫👩🏽‍💻と𠮷野家。"],
            ["数式BBLMATH12Xです。", "test@example.orgに送る。"],
            ["漢字とがとｶﾀｶﾅ。", "次だ。"],
            ["あれ！？", "もう？"],
        ]:
            text = "".join(sentences)
            with self.subTest(text=text):
                self.assertEqual(self.seg.split_sents(text), sentences)
                self.assertEqual(self.seg.nlp(text).text, text)
                words, spaces = self.seg.tokenize_with_spaces(text)
                self.assertEqual("".join(x + y for x, y in zip(words, spaces)), text)
        self.assertIn("BBLMATH12X", self.seg.split_words("数式BBLMATH12Xです。"))
        self.assertIn(
            "test@example.org", self.seg.split_words("宛先はtest@example.orgです。")
        )
        self.assertIn(
            "https://example.org/a",
            self.seg.split_words("詳細はhttps://example.org/aです。"),
        )
        text = "猫が歩く。" * 2500
        self.assertEqual("".join(self.seg.split_sents(text)), text)

    def test_lemma(self):
        w, g = self.seg.tokenize_with_spaces("本を読んでいました。")
        a = japanese_lookup.analyze(w, g)
        self.assertEqual(a[w.index("読ん")].lemma, "読む")
        self.assertEqual(a[0].reading, "ホン")

    def test_translation(self):
        def translate(request, prompt):
            return TranslationResponsePayload.model_validate(
                dict(
                    paragraphs=[
                        dict(
                            par_id=p.par_id,
                            sentences=[
                                dict(sent_id=s.sent_id, target="日本語。")
                                for s in p.sentences
                            ],
                        )
                        for p in request.paragraphs
                    ]
                )
            )

        with patch.object(pipeline, "translate_segmented", translate):
            result = pipeline.run_translation_pipeline(
                "猫です。犬です！  はい。", "ja", "en"
            )
            self.assertEqual(
                [s.source_gap for s in result.paragraphs[0].sentences], ["", "  ", None]
            )
            result = pipeline.run_translation_pipeline(
                "The cat slept. The dog ran.", "en", "ja"
            )
            self.assertEqual(result.target_text, "日本語。日本語。")

    @unittest.skipUnless(os.getenv("JAPANESE_TEST_DB"), "local Japanese build")
    def test_dictionary(self):
        with patch.object(define, "DB_PATH", Path(os.environ["JAPANESE_TEST_DB"])):
            for lang, (word, *_) in PARTNERS.items():
                for left, right, x, y in [
                    ("ja", lang, "本", word),
                    (lang, "ja", word, "本"),
                ]:
                    with self.subTest(left=left, right=right):
                        pane = lambda s: dict(words=[s], spaces=[""])
                        p = PreviewPage(
                            study=pane(x),
                            translation=pane(y),
                            links={0: [0]},
                            groups={},
                        )
                        response = reader_preview(p, left, right)
                        first = response["words"][0]["meanings"][0]
                        self.assertEqual(first["gloss_lang"], right)
                        self.assertIn(
                            y.casefold(),
                            first["gloss"].casefold().replace("ِ", "").replace("َ", ""),
                        )

    @unittest.skipUnless(
        os.getenv("BINARYALIGN_READER_MODEL") == "pilot-06", "local Pilot"
    )
    @patch("api.services.aligner.ALIGN_BACKEND", "local")
    def test_alignment(self):
        from api.services.aligner import align_reader

        ja = ["猫が寝ている。", "本を読んだ。"]
        for lang, (_, a, b) in PARTNERS.items():
            for left, right, x, y in [
                ("ja", lang, ja, [a, b]),
                (lang, "ja", [a, b], ja),
            ]:
                with self.subTest(left=left, right=right):
                    req = AlignRequest(
                        src_lang=left,
                        tgt_lang=right,
                        paragraphs=[
                            dict(
                                par_id=0,
                                sentences=[
                                    dict(sent_id=i, source=u, target=v)
                                    for i, (u, v) in enumerate(zip(x, y))
                                ],
                            )
                        ],
                    )
                    page = align_reader(req)
                    side = page.src if left == "ja" else page.tgt
                    self.assertEqual(
                        "".join(w + g for w, g in zip(side.words, side.spaces)),
                        "".join(ja),
                    )
                    links = (
                        page.align.src_to_tgt if left == "ja" else page.align.tgt_to_src
                    )
                    for anchor in ("猫", "本"):
                        self.assertTrue(links.get(side.words.index(anchor)))
                    for i, js in page.align.src_to_tgt.items():
                        for j in js:
                            self.assertEqual(page.src.sent_ids[i], page.tgt.sent_ids[j])
                            self.assertIn(i, page.align.tgt_to_src[j])
                            self.assertTrue(
                                all(
                                    page.align.src_to_tgt[k] == js
                                    for k in page.align.tgt_to_src[j]
                                )
                            )


class MixedLanguagePage(unittest.TestCase):
    def test_direction_and_explain_prompts(self):
        from api.services.gemini import annotation_prompt, load_prompt

        english = load_prompt("translate_keyed.txt", "ja", "en")
        self.assertIn("Copy entries already in English verbatim", english)
        self.assertNotIn("Use natural Japanese punctuation", english)
        self.assertIn("Use natural Japanese punctuation", load_prompt("translate_keyed.txt", "en", "ja"))
        self.assertEqual(annotation_prompt("en", "ja", True).count("Explain particles"), 1)

    def test_reversed_front_matter(self):
        note = "This file is encoded in Japanese."
        source = note + "\n\n羅生門"
        def reply(text):
            return TranslationResponsePayload(paragraphs=[
                dict(par_id=i, sentences=[dict(sent_id=0, target=value)])
                for i, value in enumerate([text, "Rashōmon"])
            ])
        wrong = reply("このファイルは日本語でエンコードされています。")
        with patch.object(pipeline, "translate_segmented", side_effect=[wrong, reply(note)]) as call:
            result = pipeline.run_translation_pipeline(source, "ja", "en")
            self.assertEqual(result.target_text, note + "\n\nRashōmon")
            self.assertIn("Japanese prose", call.call_args.args[1])
        with patch.object(pipeline, "translate_segmented", return_value=wrong):
            with self.assertRaises(pipeline.TranslationFailedError):
                pipeline.run_translation_pipeline(source, "ja", "en")
        self.assertIsNone(pipeline._direction_issue(reply("He wrote 羅生門."), "ja", "en"))
        self.assertIsNone(pipeline._direction_issue(wrong, "en", "ja"))
