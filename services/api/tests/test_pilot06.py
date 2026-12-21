"""Opt-in local integration checks. No database or remote worker required."""

import os
import unittest
from unittest.mock import patch
from api.schemas.align import AlignRequest, AlignResponse
from api.services.aligner import (
    reader_alignment,
    saved_reader_alignment,
    upgrade_saved_alignment,
)
from api.services.binaryalign_model import _local_aligner, score_page


@unittest.skipUnless(
    os.getenv("BINARYALIGN_READER_MODEL") == "pilot-06",
    "requires the local Pilot 06 bundle",
)
class Integration(unittest.TestCase):
    def test_reader_pages(self):
        a = _local_aligner()
        ar = "وصل القطار إلى باريس."
        partners = {
            "en": "The train arrived in Paris.",
            "fr": "Le train est arrivé à Paris.",
            "it": "Il treno è arrivato a Parigi.",
            "es": "El tren llegó a París.",
            "de": "Der Zug kam in Paris an.",
        }
        for l, r, x, y in [
            *(("ar", lang, ar, text) for lang, text in partners.items()),
            *((lang, "ar", text, ar) for lang, text in partners.items()),
            ("en", "es", "Members vote.", "Los miembros votan."),
            ("fr", "de", "Je ne sais pas.", "Ich weiß es nicht."),
            ("it", "en", "Il caffè è pronto.", "The coffee is ready."),
            (
                "en",
                "es",
                "My time-tested plan costs $25.",
                "Mi plan de eficacia probada cuesta 25 dólares.",
            ),
            ("en", "es", "...", "..."),
            ("en", "es", "", "Nada."),
        ]:
            req = AlignRequest(
                src_lang=l,
                tgt_lang=r,
                paragraphs=[
                    dict(par_id=i, sentences=[dict(sent_id=i, source=x, target=y)])
                    for i in [3, 5]
                ],
            )
            model = score_page(a, req)
            with patch(
                "api.services.aligner.apply_reader_phrase_links",
                side_effect=AssertionError,
            ):
                result = reader_alignment(req, model)
            if "ar" in (l, r):
                self.assertTrue(result.align.src_to_tgt, (l, r))
                side = result.src if l == "ar" else result.tgt
                self.assertEqual("".join(side.words).replace(" ", ""), ar.replace(" ", "") * 2)
            data = result.model_dump(by_alias=True, mode="json")
            self.assertEqual(data["readerAlignmentVersion"], 5)
            self.assertEqual(model.reader_model, "pilot-06-251-v1")
            from api.services.catalog_bucket import pack_page, read_page, reverse

            responses = {}
            for lang, ref, payload in [(l, r, data), (r, l, reverse(data))]:
                responses[lang, ref] = dict(
                    document=dict(
                        catalog_book_id="preview",
                        src_lang=lang,
                        pages=[dict(page_number=1)],
                    ),
                    reference="".join(payload["tgt"]["words"]),
                    alignment=payload,
                )
            blob = pack_page("preview", 1, responses)
            for (lang, ref), response in responses.items():
                self.assertEqual(read_page(blob, "preview", 1, lang, ref), response)
            previous = {**data, "readerAlignmentVersion": 4}
            self.assertIs(saved_reader_alignment(previous, l, r), previous)
            self.assertEqual(AlignResponse.model_validate(data), result)
            self.assertIs(saved_reader_alignment(data, l, r), data)
            self.assertIs(upgrade_saved_alignment(data, l, r), data)
            for left, right, fw, bw in [
                (
                    result.src,
                    result.tgt,
                    result.align.src_to_tgt,
                    result.align.tgt_to_src,
                ),
                (
                    result.tgt,
                    result.src,
                    result.align.tgt_to_src,
                    result.align.src_to_tgt,
                ),
            ]:
                for i, js in fw.items():
                    for j in js:
                        self.assertEqual(left.sent_ids[i], right.sent_ids[j])
                        self.assertIn(i, bw[j])
                        self.assertTrue(all(fw[k] == js for k in bw[j]))
            student = a.binaryalign.reader
            try:
                a.binaryalign.reader = None
                old = reader_alignment(req, score_page(a, req))
                self.assertEqual(old.src, result.src)
                self.assertEqual(old.tgt, result.tgt)
                self.assertIn(old.reader_alignment_version, (0, 3))
            finally:
                a.binaryalign.reader = student


class UploadRouting(unittest.TestCase):
    def test_worker_identity_and_legacy_isolation(self):
        from api.services import aligner
        pane = dict(words=["Hello"], spaces=[""], sent_ids=[0], par_ids=[0],
                    sent_to_par_ids={0: 0}, sent_to_word_ids={0: [0]},
                    par_to_sent_ids={0: [0]}, par_to_word_ids={0: [0]})
        payload = dict(src=pane, tgt=pane, align=dict(src_to_tgt={0: [0]}, tgt_to_src={0: [0]}))
        req = AlignRequest(src_lang="en", tgt_lang="es", paragraphs=[])
        with (patch.object(aligner, "ALIGN_BACKEND", "modal"),
              patch.object(aligner, "READER_MODE", "pilot-06"),
              patch.object(aligner.modal.Cls, "from_name") as lookup):
            self.assertIs(upgrade_saved_alignment(payload, "en", "es"), payload)
            lookup.assert_not_called()
            remote = lookup.return_value.return_value.align.remote
            for name in (None, "pilot-06-191-v1"):
                remote.return_value = dict(payload, reader_model=name)
                with self.assertRaises(RuntimeError):
                    aligner.align_reader(req)
            remote.return_value = dict(payload, reader_model="pilot-06-251-v1")
            result = aligner.align_reader(req)
            self.assertEqual(result.reader_alignment_version, 5)
            self.assertEqual(result.model_dump(by_alias=True)["readerAlignmentVersion"], 5)

    def test_local_https_routes_only_arabic_to_checkout_pilot(self):
        from api.services import aligner
        from api.services.binaryalign_model import _local_aligner

        with (
            patch.object(aligner, "ALIGN_BACKEND", "modal"),
            patch.object(aligner, "READER_MODE", "student"),
            patch.object(aligner.modal.Cls, "from_name") as remote,
            patch("api.services.binaryalign_model.align_locally") as local,
            patch.object(aligner, "reader_alignment"),
        ):
            local.return_value.reader_model = "pilot-06-251-v1"
            remote.return_value.return_value.align.remote.side_effect = RuntimeError("hosted")
            for source, target in [("ar", "fr"), ("it", "ar")]:
                req = AlignRequest(src_lang=source, tgt_lang=target, paragraphs=[])
                with patch.object(aligner, "LOCAL_HTTPS", True):
                    aligner.align_reader(req)
                    local.assert_called_with(req, local_pilot=True)
                with patch.object(aligner, "LOCAL_HTTPS", False), self.assertRaisesRegex(RuntimeError, "hosted"):
                    aligner.align_reader(req)
            with patch.object(aligner, "LOCAL_HTTPS", True), self.assertRaisesRegex(RuntimeError, "hosted"):
                aligner.align_reader(AlignRequest(src_lang="en", tgt_lang="de", paragraphs=[]))

        from pathlib import Path
        with patch("api.services.binaryalign_model.Aligner") as build:
            _local_aligner.__wrapped__(local_pilot=True)
            self.assertEqual(build.call_args.kwargs["reader_mode"], "pilot-06")
            self.assertEqual(Path(build.call_args.kwargs["ckpt_path"]),
                             Path(__file__).resolve().parents[3] / "artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt")
