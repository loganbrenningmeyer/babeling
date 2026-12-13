import gzip
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException

from api.services import catalog_archive as archive, catalog_storage as storage
from api.services.catalog_bucket import digest
from api.services.catalog_payloads import catalog_alignment, catalog_image


class CatalogArchiveTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.objects = self.root / "archive/v1"
        self.objects.mkdir(parents=True)

        def store(data):
            checksum = digest(data)
            (self.objects / checksum).write_bytes(data)
            return checksum

        self.image = store(b"photo")
        header = json.dumps([42, "en", "fr", digest("Après".encode())]).encode()
        self.group = store(gzip.compress(header + b'\t{"align":{"version":1}}'))
        pin = store(json.dumps(dict(version=1, images={"7": self.image},
                                    groups={"40": self.group})).encode())
        env = patch.dict(os.environ, CATALOG_ARCHIVE_SHA256=pin, CATALOG_BUCKET_RELEASES="",
                         BABELING_CATALOG_MIRROR=folder.name)
        env.start()
        self.addCleanup(env.stop)
        for fn in (archive._index, archive._records, storage._client):
            fn.cache_clear()
            self.addCleanup(fn.cache_clear)
        self.db = Mock()
        self.row = SimpleNamespace(catalog_payload_id=42, src_lang="en", tgt_lang="fr",
                                   translated_text="Après", alignment_data={})
        self.photo = SimpleNamespace(catalog_payload_id=7, byte_length=5, content_sha256=self.image)

    def test_historical_reads_and_inline_edits(self):
        self.assertEqual(catalog_alignment(self.db, self.row), {"align": {"version": 1}})
        self.assertEqual(catalog_image(self.db, self.photo), b"photo")
        self.row.alignment_data = {"edited": True}
        self.assertEqual(catalog_alignment(self.db, self.row), self.row.alignment_data)
        self.db.execute.assert_not_called()

    def test_unavailable_or_wrong_objects_never_query_foreign_tables(self):
        for change in (dict(translated_text="stale"), dict(src_lang="de"),
                       dict(tgt_lang="it"), dict(catalog_payload_id=39), dict(catalog_payload_id=41)):
            with patch.multiple(self.row, **change), self.assertRaises(HTTPException) as caught:
                catalog_alignment(self.db, self.row)
            self.assertEqual(caught.exception.status_code, 503)
        archive._records.cache_clear()
        (self.objects / self.group).write_bytes(b"corrupt")
        (self.objects / self.image).unlink()
        for fn, row in [(catalog_alignment, self.row), (catalog_image, self.photo)]:
            with self.assertRaises(HTTPException) as caught:
                fn(self.db, row)
            self.assertEqual(caught.exception.status_code, 503)
        self.db.execute.assert_not_called()

    def test_generation_suffix_in_original_mirror(self):
        folder = self.root / "2026-12-12"
        folder.mkdir()
        (folder / "cover").write_bytes(b"cover")
        with storage._client().get_object(Bucket="mirror", Key="copies/2026-12-12-01/cover")["Body"] as f:
            self.assertEqual(f.read(), b"cover")
