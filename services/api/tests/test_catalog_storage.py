import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from api.services import catalog_storage as storage
from api.services.catalog_payloads import catalog_alignment, catalog_image


class CatalogStorageTest(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.identity = SimpleNamespace(book_id="book", catalog_release="v1", build_signature="sig",
                                        document_id=10, page_id=12, page_number=4, lang="fr")
        self.db.execute.return_value.one_or_none.return_value = self.identity
        self.db.execute.return_value.scalar_one_or_none.return_value = b"db"
        self.row = SimpleNamespace(document_page_id=12, src_lang="fr", tgt_lang="en",
                                   catalog_payload_id=24, translated_text="hello", alignment_data={})
        self.page = dict(document=dict(document_id=10, pages=[dict(id=12)]),
                         reference="hello", alignment={"version": 1})
        pin = dict(release="v1", build="sig", key="key", sha256="checksum")
        env = patch.dict(os.environ, CATALOG_BUCKET_RELEASES=json.dumps({"book": pin}))
        env.start()
        self.addCleanup(env.stop)
        release = patch.object(storage, "_release")
        self.release = release.start().return_value
        self.addCleanup(release.stop)
        self.release.page.return_value = self.page

    def test_release_switch_tracks_database_identity_and_rollback(self):
        new = dict(release="v2", build="sig", key="next", sha256="new")
        with patch.dict(os.environ, CATALOG_BUCKET_TRANSITION=json.dumps({"book": new})):
            for version, key in [("v1", "key"), ("v2", "next"), ("v1", "key")]:
                self.identity.catalog_release = version
                self.assertIs(storage.bucket_page(self.db, self.row), self.page)
                self.assertEqual(storage._release.call_args.args[1], key)
            self.identity.catalog_release = "v2"
            self.identity.build_signature = "stale"
            self.assertIsNone(storage.bucket_page(self.db, self.row))
            self.identity.build_signature = "sig"
            self.identity.catalog_release = "v3"
            self.assertIsNone(storage.bucket_page(self.db, self.row))

    def test_disabled_uses_inline_without_lookup(self):
        self.row.alignment_data = {"local": True}
        with patch.dict(os.environ, CATALOG_BUCKET_RELEASES=""):
            self.assertEqual(catalog_alignment(self.db, self.row), {"local": True})
        self.db.execute.assert_not_called()

    def test_both_paths_prefer_verified_release_without_mutating_sql(self):
        for payload_id in (None, 24):
            self.row.catalog_payload_id = payload_id
            self.row.alignment_data = {"readerAlignmentVersion": 2}
            self.page["alignment"] = {"readerAlignmentVersion": 5}
            self.assertIs(catalog_alignment(self.db, self.row), self.page["alignment"])
            self.assertIs(storage.published_bucket_page(self.identity, "fr", "en", self.row), self.page)
            self.assertEqual(self.row.alignment_data, {"readerAlignmentVersion": 2})

    def test_stale_or_unavailable_release_keeps_inline_fallback(self):
        self.row.alignment_data = {"original": True}
        self.page["reference"] = "different text"
        self.assertIsNone(storage.published_bucket_page(self.identity, "fr", "en", self.row))
        self.assertIs(catalog_alignment(self.db, self.row), self.row.alignment_data)
        self.release.page.side_effect = TimeoutError
        self.assertIs(catalog_alignment(self.db, self.row), self.row.alignment_data)
        self.assertIsNone(storage.published_bucket_page(self.identity, "fr", "en", self.row))

    def test_non_catalog_page_never_reads_bucket(self):
        self.db.execute.return_value.one_or_none.return_value = None
        self.row.catalog_payload_id = None
        self.row.alignment_data = {"private": True}
        self.assertIs(catalog_alignment(self.db, self.row), self.row.alignment_data)
        self.release.page.assert_not_called()

    def test_personal_translation_precedes_shared_release(self):
        from api.routes import page_translations as routes

        progress = SimpleNamespace(id=3, translation_edition=None)
        self.db.get.return_value = SimpleNamespace(
            page_id=12, translated_text="personal", alignment_data={"readerAlignmentVersion": 5}
        )
        with patch.object(routes, "_assert_page_access"), patch.object(
            routes, "progress_for_page", return_value=progress
        ):
            result = routes.load_page_translation(
                SimpleNamespace(method="GET"), 12, "fr", "en", self.db, SimpleNamespace(id=7)
            )
        self.assertEqual(result.page_translation.translated_text, "personal")
        self.db.execute.assert_not_called()
        self.release.page.assert_not_called()

    def test_pin_mismatch_and_historical_edition(self):
        self.identity.catalog_release = "v2"
        self.assertIsNone(storage.bucket_page(self.db, self.row))
        self.db.execute.return_value.one_or_none.return_value = None
        self.assertIsNone(storage.bucket_page(self.db, self.row))
        self.release.page.assert_not_called()

    def test_alignment_identity_and_fallback(self):
        self.assertEqual(catalog_alignment(self.db, self.row), self.page["alignment"])
        self.release.page.assert_called_once_with(4, "fr", "en")
        self.db.execute.return_value.scalar_one_or_none.return_value = {"database": True}
        self.page["document"]["pages"][0]["id"] = 99
        self.assertEqual(catalog_alignment(self.db, self.row), {"database": True})
        self.release.page.side_effect = TimeoutError
        self.assertEqual(catalog_alignment(self.db, self.row), {"database": True})

    def test_image_verifies_hash_against_authorized_row(self):
        row = SimpleNamespace(id=7, document_id=10, byte_length=2,
                              content_sha256=storage.digest(b"ok"), catalog_payload_id=2)
        self.release.image.return_value = b"ok"
        self.assertEqual(catalog_image(self.db, row), b"ok")
        self.release.image.return_value = b"xx"
        self.assertEqual(catalog_image(self.db, row), b"db")

    def test_original_edition_without_release_id_uses_matching_pin(self):
        self.identity.catalog_release = None
        self.identity.page_id = 12
        self.row.catalog_payload_id = None
        self.row.alignment_data = self.page["alignment"]
        pins = json.loads(os.environ["CATALOG_BUCKET_RELEASES"])
        pins["book"]["release"] = None
        with patch.dict(os.environ, CATALOG_BUCKET_RELEASES=json.dumps(pins)):
            self.assertEqual(storage.published_bucket_page(self.identity, "fr", "en", self.row), self.page)
            self.row.alignment_data = {"legacy": True}
            self.assertIs(storage.published_bucket_page(self.identity, "fr", "en", self.row), self.page)

    def test_image_only_page_must_have_no_translation(self):
        self.identity.page_id = 12
        self.assertIsNone(storage.published_bucket_page(self.identity, "fr", "en", None))
        self.page.update(alignment=None, reference="")
        self.assertEqual(storage.published_bucket_page(self.identity, "fr", "en", None), self.page)

    def test_saved_layout_requires_matching_document_and_page(self):
        self.identity.page_id = 12
        doc = SimpleNamespace(id=10, src_lang="fr", total_pages=8)
        self.release.document.return_value = self.page["document"]
        self.assertEqual(storage.saved_bucket_document(self.db, doc, 4), self.page["document"])
        self.assertIsNone(storage.saved_bucket_document(self.db, doc, None))
        self.identity.page_id = 13
        self.assertIsNone(storage.saved_bucket_document(self.db, doc, 4))

    def test_cover_must_match_editorial_hash(self):
        self.db.execute.return_value.first.return_value = self.identity
        self.identity.editorial_cover_id = storage.digest(b"published")
        self.release.cover.return_value = b"published"
        self.assertEqual(storage.bucket_cover(self.db, book_id="book"), b"published")
        self.release.cover.return_value = b"other"
        self.assertIsNone(storage.bucket_cover(self.db, cover_id=self.identity.editorial_cover_id))


class LocalMirrorTest(unittest.TestCase):
    def test_expansion_extends_snapshot_and_uses_archive_successor(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder, patch.dict(os.environ):
            os.environ.pop("CATALOG_ARCHIVE_SHA256", None)
            root = Path(folder)
            manifest = root / "releases.json"
            manifest.write_text(json.dumps({"pilot": {"release": "chosen"}}))
            for name, old, new in [("z", "a", "b"), ("a", "b", "c")]:
                release = root / "releases" / name
                release.mkdir(parents=True)
                pins = {"pilot": {"release": "other"}, name: {"release": new}}
                (release / "published.json").write_text(json.dumps({"pins": pins, "archive": new * 64}))
                (release / "archivepins.json").write_text(json.dumps({"old": old * 64, "new": new * 64}))
            archive = root / "archive/v1"
            archive.mkdir(parents=True)
            (archive / ("c" * 64)).touch()
            storage.load_mirror_releases(root, manifest)
            pins = json.loads(os.environ["CATALOG_BUCKET_RELEASES"])
            self.assertEqual(pins["pilot"]["release"], "chosen")
            self.assertEqual(set(pins), {"pilot", "a", "z"})
            self.assertEqual(os.environ["CATALOG_ARCHIVE_SHA256"], "c" * 64)
