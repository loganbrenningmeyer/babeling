from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pymupdf
from fastapi import HTTPException, UploadFile

from api.routes import pdf_demo


class PdfDemoStoreTests(TestCase):
    def test_reopen_private_page_and_regenerate_after_parser_upgrade(self):
        with pymupdf.open() as document:
            document.new_page().insert_text((40, 50), "Saved passage")
            original = document.tobytes()
        with TemporaryDirectory() as tmp, patch.object(pdf_demo, "STORE_PATH", Path(tmp) / "demo.db"):
            imported = pdf_demo.import_demo_pdf(UploadFile(BytesIO(original), filename="example.pdf"), "owner")
            key = imported["id"]
            first = pdf_demo.saved_demo_page(key, 1, "owner")
            with patch.object(pdf_demo, "preview_page", side_effect=AssertionError("reparsed a saved page")):
                self.assertEqual(pdf_demo.saved_demo_page(key, 1, "owner"), first)
            with self.assertRaises(HTTPException) as denied:
                pdf_demo.saved_demo_page(key, 1, "another owner")
            self.assertEqual(denied.exception.status_code, 404)
            with patch.object(pdf_demo, "LAYOUT_VERSION", first["version"] + 1):
                regenerated = pdf_demo.saved_demo_page(key, 1, "owner")
            self.assertEqual(regenerated["version"], first["version"] + 1)
            self.assertEqual(regenerated["regions"], first["regions"])
