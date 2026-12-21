import gzip
import hashlib
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from services.api.scripts import restore_dictionary


class RestoreDictionaryTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, BABELING_ARABIC_BETA="0", BABELING_KOREAN_BETA="0", BABELING_JAPANESE_BETA="0", BABELING_PORTUGUESE_BETA="0"))
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "definitions.sqlite"

    def test_existing_legacy_file_is_rejected_and_preserved(self):
        self.path.touch()
        with self.assertRaisesRegex(RuntimeError, "V3 reader dictionary"):
            restore_dictionary.restore(self.path)
        self.assertEqual(self.path.read_bytes(), b"")

    def test_recovery_verifies_content_before_publish(self):
        db = sqlite3.connect(self.path)
        db.executescript("PRAGMA user_version=3; CREATE TABLE dict_entries(spelling, source_id);")
        db.close()
        data = self.path.read_bytes()
        self.path.unlink()
        digest = hashlib.sha256(data).hexdigest()
        bucket = Mock()

        def download(name, key, destination):
            self.assertEqual(key, f"dictionary/{digest}.sqlite.gz")
            Path(destination).write_bytes(gzip.compress(payload))

        bucket.client.return_value.download_file.side_effect = download
        env = dict(AWS_ENDPOINT_URL="https://example.invalid", AWS_DEFAULT_REGION="auto",
                   AWS_S3_BUCKET_NAME="test")
        with patch.dict(os.environ, env), patch.object(restore_dictionary, "SHA256", digest), \
                patch.dict("sys.modules", {"boto3": bucket, "botocore.config": Mock()}):
            payload = data + b"unexpected"
            with self.assertRaisesRegex(RuntimeError, "checksum mismatch"):
                restore_dictionary.restore(self.path)
            self.assertEqual(list(self.path.parent.iterdir()), [])
            payload = data
            restore_dictionary.restore(self.path)
            self.assertEqual(self.path.read_bytes(), data)
            restore_dictionary.restore(self.path)
            self.assertEqual(bucket.client.return_value.download_file.call_count, 2)

    def test_beta_preserves_an_existing_unpinned_volume(self):
        self.path.write_bytes(b"previous release")
        with patch.dict(os.environ, BABELING_ARABIC_BETA="1"):
            with self.assertRaisesRegex(RuntimeError, "fresh release path"):
                restore_dictionary.restore(self.path)
        self.assertEqual(self.path.read_bytes(), b"previous release")

    def test_beta_requires_readings_even_for_a_pinned_v3(self):
        db = sqlite3.connect(self.path)
        db.executescript("""
            PRAGMA user_version=3;
            CREATE TABLE dict_entries(spelling, source_id);
            CREATE TABLE ar_reading(form, vocalized, ipa, kind, evidence_id);
        """)
        db.close()
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        with patch.dict(os.environ, BABELING_ARABIC_BETA="1"), patch.object(
            restore_dictionary, "ARABIC_SHA256", digest
        ), self.assertRaisesRegex(RuntimeError, "Missing Arabic"):
            restore_dictionary.restore(self.path)

    def test_korean_requires_a_fresh_volume_even_with_arabic_enabled(self):
        self.path.write_bytes(b"arabic release")
        with patch.dict(os.environ, BABELING_ARABIC_BETA="1", BABELING_KOREAN_BETA="1"):
            with self.assertRaisesRegex(RuntimeError, "fresh release path"):
                restore_dictionary.restore(self.path)
        self.assertEqual(self.path.read_bytes(), b"arabic release")

    def test_combined_release_rejects_old_volume(self):
        self.path.write_bytes(b"korean release")
        for korean in ("0", "1"):
            with patch.dict(os.environ, BABELING_KOREAN_BETA=korean, BABELING_JAPANESE_BETA="1"):
                with self.assertRaisesRegex(RuntimeError, "fresh release path"):
                    restore_dictionary.restore(self.path)
        self.assertEqual(self.path.read_bytes(), b"korean release")

    @unittest.skipUnless(os.getenv("JAPANESE_TEST_DB"), "combined release")
    def test_combined_pin(self):
        with patch.dict(os.environ, BABELING_KOREAN_BETA="1", BABELING_JAPANESE_BETA="1"):
            restore_dictionary.restore(Path(os.environ["JAPANESE_TEST_DB"]))

    def test_portuguese_release_is_independent_of_public_switch(self):
        target = self.path.with_name(restore_dictionary.PORTUGUESE_FILENAME)
        target.write_bytes(b"old dictionary")
        with self.assertRaisesRegex(RuntimeError, "fresh release path"):
            restore_dictionary.restore(target)
        self.assertEqual(target.read_bytes(), b"old dictionary")
        self.path.write_bytes(b"old dictionary")
        with patch.dict(os.environ, BABELING_PORTUGUESE_BETA="1"):
            with self.assertRaisesRegex(RuntimeError, "fresh release path"):
                restore_dictionary.restore(self.path)

    def test_portuguese_filename_selects_pin_before_public_launch(self):
        target = self.path.with_name(restore_dictionary.PORTUGUESE_FILENAME)
        target.write_bytes(b"candidate")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        with patch.dict(os.environ, BABELING_ARABIC_BETA="1"), patch.object(
            restore_dictionary, "PORTUGUESE_SHA256", digest
        ), patch.object(restore_dictionary, "validate") as validate:
            restore_dictionary.restore(target)
            validate.assert_called_once_with(target, True, False, False, True)

    def test_portuguese_requires_partner_glosses(self):
        with sqlite3.connect(self.path) as db:
            db.executescript("""
                PRAGMA user_version=3;
                CREATE TABLE dict_entries(lang, lemma, spelling, source_id, gloss_lang);
            """)
        with self.assertRaisesRegex(RuntimeError, "Missing Portuguese dictionary pair with en"):
            restore_dictionary.validate(self.path, portuguese=True)

    @unittest.skipUnless(os.getenv("PORTUGUESE_TEST_DB"), "Portuguese release")
    def test_portuguese_pin(self):
        with patch.dict(os.environ, BABELING_PORTUGUESE_BETA="1"):
            restore_dictionary.restore(Path(os.environ["PORTUGUESE_TEST_DB"]))
