import base64
from io import BytesIO
import unittest

import pymupdf
from fastapi import UploadFile

from api.parsing.pdf import PdfParser
from api.routes.documents import preview_pdf_upload


class PdfUploadPreviewTest(unittest.TestCase):
    def test_catalog_language_interior_sample_and_reader_cover(self):
        with pymupdf.open() as doc:
            doc.new_page()
            doc.new_page().insert_text((30, 50), "Un exemple de texte.")
            doc.xref_set_key(doc.pdf_catalog(), "Lang", "(fr-CA)")
            expected, _ = PdfParser().render_cover_image(doc=doc)
            result = preview_pdf_upload(UploadFile(BytesIO(doc.tobytes())), None)
        self.assertEqual(result["language"], "fr-CA")
        self.assertIn("Un exemple de texte.", result["sample"])
        self.assertEqual(base64.b64decode(result["cover"].split(",")[1]), expected)
