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
