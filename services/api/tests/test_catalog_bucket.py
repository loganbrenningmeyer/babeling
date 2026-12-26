import gzip
import json
import unittest
from io import BytesIO
from unittest.mock import Mock

from api.services.catalog_bucket import expand_page, pack_page, read_page, reverse, verified_get


class CatalogBucketTest(unittest.TestCase):
    def test_directions(self):
        forward = dict(src="one", tgt="un", align=dict(srcToTgt=[1], tgtToSrc=[2]))
        for mirrored in (True, False):
            backward = reverse(forward)
            if not mirrored:
                backward["correction"] = True
            records = {}
            for a, b, data in [("en", "fr", forward), ("fr", "en", backward)]:
                doc = dict(catalog_book_id="book", src_lang=a, pages=[dict(page_number=7)])
                records[a, b] = dict(document=doc, reference=data["tgt"], alignment=data)
            blob = pack_page("book", 7, records)
            self.assertEqual(len(json.loads(gzip.decompress(blob))["alignments"]), 1 if mirrored else 2)
            for pair, expected in records.items():
                self.assertEqual(read_page(blob, "book", 7, *pair), expected)
            with self.assertRaises(ValueError):
                read_page(blob, "other", 7, "en", "fr")
            with self.assertRaises(KeyError):
                read_page(blob, "book", 7, "en", "de")

    def test_shared_text_version(self):
        def pane(lang):
            return dict(words=[lang] * 50, spaces=[" "] * 50)

        records = {}
        for a in ("en", "fr", "ja"):
            doc = dict(catalog_book_id="book", src_lang=a, pages=[dict(page_number=7)])
            for b in ("en", "fr", "ja"):
                if a == b:
                    continue
                data = None if "ja" in (a, b) and "fr" in (a, b) else dict(
                    src=pane(a), tgt=pane(b), align=dict(srcToTgt={"0": [1]}, tgtToSrc={"1": [0]}))
                records[a, b] = dict(document=doc, reference=f"text in {b}", alignment=data)
        first, second = (pack_page("book", 7, records, version) for version in (1, 2))
        self.assertEqual(expand_page(second), expand_page(first))
        for pair, expected in records.items():
            self.assertEqual(read_page(second, "book", 7, *pair), expected)
        stored = json.loads(gzip.decompress(second))
        self.assertEqual((stored["version"], len(stored["panes"]), len(stored["texts"])), (2, 3, 3))
        stored["directions"]["en-fr"]["text"] = -1
        with self.assertRaises(ValueError):
            read_page(gzip.compress(json.dumps(stored).encode()), "book", 7, "en", "fr")

    def test_corrupt_object(self):
        client = Mock()
        stream = BytesIO(b"corrupted")
        client.get_object.return_value = {"Body": stream}
        with self.assertRaises(ValueError):
            verified_get(client, "bucket", dict(key="page", sha256="0" * 64))
        self.assertTrue(stream.closed)
