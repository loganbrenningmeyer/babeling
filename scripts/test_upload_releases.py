import json
import sys
import tempfile
import types
import unittest
from hashlib import md5, sha256
from pathlib import Path

import upload_releases as tool


class ClientError(Exception):
    def __init__(self, status):
        self.response = dict(ResponseMetadata=dict(HTTPStatusCode=status))


class Bucket:
    """Enough of an S3 client for create-only uploads."""

    def __init__(self):
        self.held, self.order = {}, []

    def get_paginator(self, _):
        return self

    def paginate(self, Bucket, Prefix):
        yield dict(Contents=[dict(Key=k, Size=len(v), ETag='"%s"' % md5(v).hexdigest())
                             for k, v in self.held.items() if k.startswith(Prefix)])

    def put_object(self, Bucket, Key, Body, IfNoneMatch, ContentType, ContentMD5):
        if Key in self.held:
            raise ClientError(412)
        self.held[Key] = Body
        self.order.append(Key)

    def head_object(self, Bucket, Key):
        return dict(ContentLength=len(self.held[Key]), ETag='"%s"' % md5(self.held[Key]).hexdigest())


class UploadTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        fake = types.ModuleType("botocore.exceptions")
        fake.ClientError = ClientError
        before = {k: sys.modules.get(k) for k in ("botocore", "botocore.exceptions")}
        sys.modules.update({"botocore": types.ModuleType("botocore"), "botocore.exceptions": fake})
        self.addCleanup(lambda: [sys.modules.pop(k) if v is None else sys.modules.__setitem__(k, v)
                                 for k, v in before.items()])
        base = "candidates/new/0123456789abcdef/reader/book"
        page = self.write(f"{base}/pages/00001.json.gz", b"page")
        image = dict(key="copies/reader/images/x", bytes=3, sha256="0" * 64)
        manifest = self.write(f"{base}/manifest.json", json.dumps(
            dict(book="book", pages={"1": page}, images={"cover": image})).encode())
        self.pins = self.root / "releases.json"
        self.pins.write_text(json.dumps({"book": manifest}))
        self.bucket = Bucket()
        self.bucket.held["copies/reader/images/x"] = b"img"

    def write(self, key, data):
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return dict(key=key, sha256=sha256(data).hexdigest(), bytes=len(data))

    def upload(self):
        return tool.upload(self.bucket, "b", *tool.catalog_objects(self.pins), workers=2, say=lambda _: None)

    def test_pages_go_before_their_manifest_and_a_rerun_sends_nothing(self):
        self.assertEqual(self.upload(), 2)
        self.assertTrue(self.bucket.order[-1].endswith("manifest.json"))
        self.assertEqual(self.upload(), 0)

    def test_an_existing_different_object_stops_the_upload(self):
        key = next(k for k in tool.catalog_objects(self.pins)[1][0])
        self.bucket.held[key] = b"else"
        with self.assertRaisesRegex(ValueError, "different object"):
            self.upload()
        self.assertEqual(self.bucket.held[key], b"else")
        self.assertEqual(self.bucket.order, [])

    def test_a_missing_image_or_damaged_file_stops_the_upload(self):
        del self.bucket.held["copies/reader/images/x"]
        with self.assertRaisesRegex(ValueError, "missing from the bucket"):
            self.upload()
        next(self.root.glob("**/00001.json.gz")).write_bytes(b"torn")
        self.bucket.held["copies/reader/images/x"] = b"img"
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.upload()


if __name__ == "__main__":
    unittest.main()
