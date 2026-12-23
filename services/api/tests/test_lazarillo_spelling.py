"""Verify the source correction against the local published page when available."""
import gzip
import json
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from api.services.catalog_bucket import PublicRelease, reverse
from api.services.catalog_spelling import reading_alignment
from api.services.catalog_storage import _Mirror

CONFIG = Path.home() / ".config/babeling/catalog-mirror"


@unittest.skipUnless(CONFIG.is_file(), "local catalog mirror required")
class LazarilloTest(unittest.TestCase):
    def test_reading_views(self):
        path = Path(CONFIG.read_text().strip())
        pins = json.loads(path.read_text())
        pin = pins["lazarillo"]
        root = next(p for p in path.parents if (p / pin["key"]).is_file())
        release = PublicRelease(_Mirror(root), "mirror", pin, "lazarillo")
        page = json.loads(gzip.decompress(release._page_blob(35)))
        db = Mock()
        db.get_bind.return_value.dialect.name = "postgresql"
        row = db.execute.return_value.first.return_value = Mock(
            book_id="lazarillo", original_page=235457, original_lang="es",
            release_sha=None, build_signature=pin["build"], catalog_release=pin["release"],
        )
        seen = set()
        with patch.dict(os.environ, {"CATALOG_BUCKET_RELEASES": json.dumps(pins)}):
            for key, pair in page["alignments"].items():
                if "es" not in key.split("-"):
                    continue
                other = key.replace("es", "").strip("-")
                data = pair if key.startswith("es") else reverse(pair)
                fixed = reading_alignment(db, 235457, "es", other, data)
                self.assertEqual(data["src"]["words"][311], "êbase")
                self.assertEqual(fixed["src"]["words"][311], "Íbase")
                words = fixed["src"]["words"].copy()
                words[311] = "êbase"
                self.assertEqual(dict(fixed["src"], words=words), data["src"])
                self.assertEqual(fixed["align"], data["align"])
                self.assertEqual(reverse(fixed), reading_alignment(db, 1, other, "es", reverse(data)))
                row.original_page = 123
                self.assertIs(reading_alignment(db, 123, "es", other, data), data)
                row.original_page = 235457
                seen.add(other)
        self.assertEqual(seen, {"en", "de", "it", "fr"})
