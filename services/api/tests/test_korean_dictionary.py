import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unicodedata import normalize
from unittest.mock import patch

from api import config
from api.routes.annotate import annotate
from api.routes.reader_dictionary import PreviewPage, reader_preview
from api.schemas.annotate import AnnotateRequest
from babeling_nlp import define, korean_lookup
from babeling_nlp.annotation import reader_card
from babeling_nlp.learning_target import learning_target


class Morphology(unittest.TestCase):
    def test_inflection_in_context(self):
        for sentence, expected in [
            ("책을 읽었어요", "책 읽다"),
            ("선생님들께서는 오셨습니다", "선생님 오다"),
            ("물을 마셨어요", "물 마시다"),
            ("저는 학생입니다", "저 학생"),
            ("한국어를 공부했습니다", "한국어 공부하다"),
            ("길을 걸었다", "길 걷다"),
            ("음악을 들었어요", "음악 듣다"),
            ("고양이들이 잤어요", "고양이 자다"),
            ("꽃이 아름다웠다", "꽃 아름답다"),
            ("행복했어요", "행복하다"),
            ("도와주세요", "도와주다"),
        ]:
            with self.subTest(sentence=sentence):
                words = sentence.split()
                analyses = korean_lookup.analyze(words, [" "] * len(words))
                self.assertEqual([a.lemma for a in analyses], expected.split())

    def test_offsets_and_no_false_split(self):
        words = ["👩🏽‍💻", normalize("NFD", "책을"), "책을", "읽었어요", ".", "책을읽었어요"]
        analyses = korean_lookup.analyze(words, ["", "\t", "  ", "", "\n", ""])
        self.assertEqual([a.lemma for a in analyses], ["", "책", "책", "읽다", "", ""])
        self.assertEqual(analyses[3].parts, ("읽", "었", "어요"))
        self.assertNotEqual(words[1], words[2])

    def test_component_bookmark(self):
        self.assertEqual(learning_target(["책을", "읽었어요"], "ko", "읽다", "verb", "읽었어요"), (1, None))
        self.assertIsNone(learning_target(["책을", "책을"], "ko", "책", "noun", "책을"))
        self.assertIsNone(learning_target(["책을", "읽었어요"], "ko", "읽다", "verb", ""))


def pane(text):
    words = text.split()
    return dict(words=words, spaces=[" "] * (len(words) - 1) + [""],
                sent_ids=[0] * len(words), par_ids=[0] * len(words))


def preview(x, y, lang="ko", ref="en"):
    page = PreviewPage(study=pane(x), translation=pane(y),
                       links={i: [i] for i in range(len(x.split()))}, groups={})
    return reader_preview(page, lang, ref)


@unittest.skipUnless(os.getenv("KOREAN_TEST_DB"), "requires the Korean V3 build")
class Reader(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(define, "DB_PATH", Path(os.environ["KOREAN_TEST_DB"])))
        self.enterContext(patch.multiple(config, KOREAN_BETA=True, ARABIC_BETA=True))

    def test_both_directions(self):
        korean = "책을 읽었어요"
        for lang, other in {"en": "book read", "de": "Buch lesen", "it": "libro leggere",
                            "fr": "livre lire", "es": "libro leer", "ar": "الكتاب قرأ"}.items():
            with self.subTest(lang=lang):
                forward = preview(korean, other, "ko", lang)
                reverse = preview(other, korean, lang, "ko")
                for i, lemma in enumerate(("책", "읽다")):
                    self.assertEqual(forward["morphology"][i]["lemma"], lemma)
                    first = forward["words"][i]["meanings"][0]
                    self.assertEqual((first["lemma"], first["gloss_lang"]), (lemma, lang))
                    back = reverse["words"][i]["meanings"][0]
                    self.assertEqual(back["gloss_lang"], "ko")
                    self.assertIn(lemma, back["gloss"])

    def test_homographs_and_unknowns(self):
        for x, y in [("눈이 내렸다", "snow fell"), ("눈을 감았다", "eye closed"),
                     ("차를 마셨어요", "tea drank"), ("차를 운전했다", "car drove")]:
            top = preview(x, y)["words"][0]["meanings"][0]
            self.assertIn(y.split()[0], top["gloss"])
        self.assertIsNone(preview("쀍쀍쀍", "unknown")["words"][0])
        self.assertFalse(any(c["gloss_lang"] == "ko" for c in define.get_definition_candidates("book", "en")))

    def test_explain_matches_preview(self):
        page = preview("책을 읽었어요", "book read")
        req = AnnotateRequest(src_lang="en", tgt_lang="ko", src=pane("book read"),
                              tgt=pane("책을 읽었어요"), tgt_idx=1, tgt_to_src={1: [1]},
                              dictionary_first=True)

        def generate(**args):
            self.assertEqual({c["gloss_lang"] for c in args["candidates"]}, {"en"})
            entry = next(c for c in args["candidates"] if c["lemma"] == "읽다")
            data = dict(lemma="읽다", pos_lemma="verb", pos_form="verb", gloss="read",
                        sense_id=entry["senses"][0]["id"], ipa_form="", ipa_lemma="",
                        explanation="Polite past.", examples=[])
            return reader_card(data, args["tgt_word"], "ko", args["candidates"])

        with patch("api.routes.annotate.generate_card", generate):
            card = annotate(req, SimpleNamespace(headers={}))
        self.assertEqual(card.definition.form, "읽었어요")
        self.assertEqual(card.definition.sense_key, page["words"][1]["meanings"][0]["id"])
