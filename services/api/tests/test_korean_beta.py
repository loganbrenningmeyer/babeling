import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from api import config
from api.routes.reading_languages import check_pair
from api.schemas.align import AlignRequest
from api.services import translation_pipeline as pipeline
from babeling_nlp.schemas.translate import TranslationResponsePayload

PARTNERS = {
    "en": ("The train arrived in Paris.", "The cat is sleeping under the table."),
    "es": ("El tren llegó a París.", "El gato duerme debajo de la mesa."),
    "fr": ("Le train est arrivé à Paris.", "Le chat dort sous la table."),
    "it": ("Il treno è arrivato a Parigi.", "Il gatto dorme sotto il tavolo."),
    "de": ("Der Zug kam in Paris an.", "Die Katze schläft unter dem Tisch."),
    "ar": ("وصل القطار إلى باريس.", "تنام القطة تحت الطاولة."),
}
ANCHORS = {
    "en": ("train", "cat"), "fr": ("train", "chat"), "es": ("tren", "gato"),
    "de": ("Zug", "Katze"), "it": ("treno", "gatto"), "ar": ("القطار", "القطة"),
}
KOREAN = ("기차가 파리에 도착했다.", "고양이가 탁자 아래에서 자고 있다.")


class KoreanBetaTest(unittest.TestCase):
    def test_independent_flags(self):
        for ar in (True, False):
            for ko in (True, False):
                with patch.multiple(config, KOREAN_BETA=ko, ARABIC_BETA=ar):
                    check_pair("en", "de")
                    for lang in PARTNERS:
                        for pair in (("ko", lang), (lang, "ko")):
                            for kind in ("txt", "epub", "pdf"):
                                if ko and (lang != "ar" or ar) and kind != "pdf":
                                    check_pair(*pair, kind)
                                else:
                                    with self.assertRaises(HTTPException):
                                        check_pair(*pair, kind)
                    for lang in ("ko", "ja"):
                        with self.assertRaises(HTTPException):
                            check_pair("ko", lang)

    def test_translation_to_worker(self):
        def translate(request, prompt):
            self.assertIn("honorifics", prompt)
            return TranslationResponsePayload.model_validate({
                "paragraphs": [
                    {"par_id": p.par_id, "sentences": [
                        {"sent_id": s.sent_id, "target": f"Line {s.sent_id}."}
                        for s in p.sentences
                    ]} for p in request.paragraphs
                ]
            })

        text = "어디야?여기!  “왜?”라고 물었다.\n\n책을 읽었어요."
        with patch.object(pipeline, "translate_segmented", translate):
            result = pipeline.run_translation_pipeline(text, "ko", "en")
        worker = AlignRequest(src_lang="ko", tgt_lang="en",
                              paragraphs=[p.model_dump() for p in result.paragraphs])
        sentences = worker.paragraphs[0].sentences
        self.assertEqual([s.source_gap for s in sentences], ["", "  ", None])
        self.assertEqual("".join(s.source + (s.source_gap or "") for s in sentences),
                         text.split("\n")[0])
        self.assertEqual(worker.paragraphs[1].sentences[0].source, "책을 읽었어요.")

    @unittest.skipUnless(os.getenv("BINARYALIGN_READER_MODEL") == "pilot-06", "local Pilot bundle")
    def test_reader_pairs(self):
        from api.services.aligner import reader_alignment
        from api.services.binaryalign_model import _local_aligner, score_page

        model = _local_aligner()
        for lang, translations in PARTNERS.items():
            for left, right, xs, ys in [
                ("ko", lang, KOREAN, translations), (lang, "ko", translations, KOREAN)
            ]:
                with self.subTest(left=left, right=right):
                    req = AlignRequest(src_lang=left, tgt_lang=right, paragraphs=[
                        dict(par_id=1, sentences=[
                            dict(sent_id=i, source=x, target=y)
                            for i, (x, y) in enumerate(zip(xs, ys))
                        ])
                    ])
                    result = reader_alignment(req, score_page(model, req))
                    side = result.src if left == "ko" else result.tgt
                    self.assertEqual(side.words, "기차가 파리에 도착했다 . 고양이가 탁자 아래에서 자고 있다 .".split())
                    links = result.align
                    forward = links.src_to_tgt if left == "ko" else links.tgt_to_src
                    partner = result.tgt if left == "ko" else result.src
                    for anchor, expected in zip(("기차가", "고양이가"), ANCHORS[lang]):
                        linked = [partner.words[i] for i in forward.get(side.words.index(anchor), [])]
                        self.assertIn(expected, linked)
                    for i, js in links.src_to_tgt.items():
                        for j in js:
                            self.assertEqual(result.src.sent_ids[i], result.tgt.sent_ids[j])
                            self.assertIn(i, links.tgt_to_src[j])
