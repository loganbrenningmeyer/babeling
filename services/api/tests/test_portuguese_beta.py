"""Personal Brazilian Portuguese reading, with no live translation or speech calls."""

import os
from importlib.util import find_spec
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from api.routes.reader_dictionary import PreviewPage, reader_preview
from babeling_nlp import define
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from api import config
from api.languages_generated import CATALOG_BUILD_LANGS, CATALOG_LANGS
from api.routes.pronounce import pronounce, regular_speech
from api.routes.reading_languages import check_upload
from api.schemas.align import AlignRequest
from api.schemas.pronounce import PronounceRequest
from api.services.gemini import load_prompt, annotation_prompt
from api.services.segmenter import get_segmenter
from api.services import translation_pipeline as pipeline
from babeling_nlp.schemas.translate import TranslationResponsePayload

PARTNERS = {
    "en": ("The cat is sleeping.", "I read a book."),
    "es": ("El gato duerme.", "Leí un libro."),
    "fr": ("Le chat dort.", "J’ai lu un livre."),
    "de": ("Die Katze schläft.", "Ich las ein Buch."),
    "it": ("Il gatto dorme.", "Ho letto un libro."),
    "ja": ("猫が寝ている。", "本を読んだ。"),
    "ko": ("고양이가 자고 있다.", "책을 읽었다."),
    "ar": ("تنام القطة.", "قرأت كتابًا."),
}
PORTUGUESE = ("O gato dorme.", "Li um livro.")


class Portuguese(unittest.TestCase):
    def test_the_catalog_has_portuguese_but_pdf_uploads_do_not(self):
        self.assertEqual(set(CATALOG_BUILD_LANGS), set(PARTNERS))
        self.assertIn("pt", CATALOG_LANGS)
        for enabled in (False, True):
            with patch.object(config, "PORTUGUESE_BETA", enabled):
                with self.assertRaises(HTTPException) as exc:
                    check_upload("pt", "pdf")
                self.assertEqual(exc.exception.status_code, 422 if enabled else 403)

    def test_prompts_and_speech(self):
        for code in PARTNERS:
            self.assertIn(
                "Brazilian Portuguese", load_prompt("translate_keyed.txt", code, "pt")
            )
            self.assertIn(
                "European Portuguese", load_prompt("translate_keyed.txt", "pt", code)
            )
            self.assertIn("attached pronouns", annotation_prompt(code, "pt", True))
        req = PronounceRequest(tgt_lang="pt", text="coração")
        with patch.object(config, "PORTUGUESE_BETA", False), self.assertRaises(
            HTTPException
        ) as exc:
            pronounce(req)
        self.assertEqual(exc.exception.status_code, 403)
        with patch(
            "api.routes.pronounce.request_audio", return_value=(b"", [])
        ) as audio:
            regular_speech(req)
            _, payload, word, prefix = audio.call_args.args
            self.assertEqual(
                (payload["voice_id"], payload["language"]), ("bruna", "pt-BR")
            )
            self.assertEqual(
                (word, prefix, payload["input"]),
                ("coração", "A palavra: ", "A palavra: coração."),
            )
            regular_speech(PronounceRequest(tgt_lang="pt", text=PORTUGUESE[0]))
            self.assertEqual(audio.call_args.args[1]["input"], PORTUGUESE[0])

    @unittest.skipUnless(find_spec("pt_core_news_sm"), "requires Portuguese spaCy model")
    def test_stable_tokens_and_sentences(self):
        seg = get_segmenter("pt")
        text = "Disseram-me que vou fazê-lo amanhã. Às três, saí do ônibus."
        words, spaces = seg.tokenize_with_spaces(text)
        self.assertEqual(
            "".join(w + s for w, s in zip(words, spaces, strict=True)), text
        )
        for form in ("Disseram-me", "fazê-lo", "Às", "do", "ônibus"):
            self.assertIn(form, words)
        self.assertEqual(
            seg.split_sents(text),
            ["Disseram-me que vou fazê-lo amanhã.", "Às três, saí do ônibus."],
        )
        response = TranslationResponsePayload(
            paragraphs=[
                dict(
                    par_id=0,
                    sentences=[
                        dict(sent_id=i, target=sentence)
                        for i, sentence in enumerate(PARTNERS["en"])
                    ],
                )
            ]
        )
        with patch.object(pipeline, "translate_segmented", return_value=response):
            result = pipeline.run_translation_pipeline(
                "  ".join(PORTUGUESE), "pt", "en"
            )
        self.assertEqual(result.paragraphs[0].sentences[0].source_gap, "  ")
        self.assertEqual(result.target_text, " ".join(PARTNERS["en"]))

    @unittest.skipUnless(find_spec("pt_core_news_sm"), "requires Portuguese spaCy model")
    @patch.object(config, "PORTUGUESE_BETA", True)
    def test_dictionary_uses_original_indices(self):
        with TemporaryDirectory() as tmp:
            database = Path(tmp) / "test.sqlite"
            with closing(sqlite3.connect(database)) as db:
                db.executescript(
                    """
                    PRAGMA user_version=3;
                    CREATE TABLE dict_form_entries(lang,form,lemma,pos,ipa);
                    CREATE VIEW dict_forms AS SELECT lang,form,lemma FROM dict_form_entries;
                    CREATE TABLE dict_entries(lang,lemma,pos,gloss_lang,source_id,spelling,ipa,senses_json);
                    INSERT INTO dict_entries VALUES
                      ('pt','ler','verb','en',1,'ler',NULL,'[{"ordinal":1,"gloss":"read"}]'),
                      ('en','read','verb','pt',2,'read',NULL,'[{"ordinal":1,"gloss":"ler"}]');
                """
                )

                self.assertEqual(define.lookup_candidates(db.cursor(), "read", "en"), [])

            def pane(text):
                words = text.split()
                return dict(words=words, spaces=[" "] * (len(words) - 1) + [""])

            pt = pane("As crianças leram os livros .")
            en = pane("The children read the books .")
            with patch.object(define, "DB_PATH", database):
                for a, b, source, target in [
                    ("pt", "en", pt, en),
                    ("en", "pt", en, pt),
                ]:
                    page = PreviewPage(
                        study=source, translation=target, links={2: [2]}, groups={}
                    )
                    result = reader_preview(page, a, b)
                    self.assertEqual(result["words"][2]["meanings"][0]["gloss_lang"], b)
                    if a == "pt":
                        self.assertEqual(result["morphology"][2]["lemma"], "ler")
                        self.assertEqual(page.study.words[2], "leram")
                        self.assertFalse(result["words"][1])

    @unittest.skipUnless(
        os.getenv("BINARYALIGN_READER_MODEL") == "pilot-06", "local Pilot"
    )
    @patch("api.services.aligner.ALIGN_BACKEND", "local")
    def test_bidirectional_reader(self):
        from api.services.aligner import align_reader

        # Match API startup. spaCy loads its curated tokenizer before SentencePiece.
        get_segmenter("pt")

        for code, sentences in PARTNERS.items():
            for a, b, left, right in (
                ("pt", code, PORTUGUESE, sentences),
                (code, "pt", sentences, PORTUGUESE),
            ):
                with self.subTest(pair=(a, b)):
                    req = AlignRequest(
                        src_lang=a,
                        tgt_lang=b,
                        paragraphs=[
                            dict(
                                par_id=0,
                                sentences=[
                                    dict(sent_id=i, source=x, target=y)
                                    for i, (x, y) in enumerate(
                                        zip(left, right, strict=True)
                                    )
                                ],
                            )
                        ],
                    )
                    page = align_reader(req)
                    pane = page.src if a == "pt" else page.tgt
                    links = (
                        page.align.src_to_tgt if a == "pt" else page.align.tgt_to_src
                    )
                    for anchor in ("gato", "livro"):
                        self.assertTrue(links.get(pane.words.index(anchor)))
                    for i, targets in page.align.src_to_tgt.items():
                        for j in targets:
                            self.assertIn(i, page.align.tgt_to_src[j])
                            self.assertEqual(page.src.sent_ids[i], page.tgt.sent_ids[j])
