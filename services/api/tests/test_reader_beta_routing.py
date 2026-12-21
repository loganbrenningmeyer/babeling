"""Check dispatch without connecting to a remote worker."""
import unittest
from unittest.mock import patch

from api.services import aligner
from api.schemas.align import AlignRequest
from api.modal_worker import READER_BETA_APP


class ReaderRouting(unittest.TestCase):
    def test_beta_routing(self):
        for source, target in (("pt", "es"), ("en", "pt"), ("ko", "ar"), ("en", "ja"), ("ja", "ko")):
            req = AlignRequest(src_lang=source, tgt_lang=target, paragraphs=[])
            with self.subTest(pair=(source, target)), patch.object(
                aligner, "ALIGN_BACKEND", "modal"
            ), patch.object(aligner.modal.Cls, "from_name") as remote:
                with patch.object(aligner, "LOCAL_HTTPS", True), patch(
                    "api.services.binaryalign_model.align_locally", side_effect=LookupError
                ) as local:
                    with self.assertRaises(LookupError):
                        aligner.align_reader(req)
                    local.assert_called_once_with(req, local_pilot=True)
                    remote.assert_not_called()
                with patch.object(aligner, "LOCAL_HTTPS", False):
                    remote.side_effect = LookupError
                    with self.assertRaises(LookupError):
                        aligner.align_reader(req)
                    remote.assert_called_once_with(READER_BETA_APP, "AlignService")
