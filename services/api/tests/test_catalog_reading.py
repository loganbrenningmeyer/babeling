import hashlib
import json
import sys
import unittest
from pathlib import Path

from api.services.catalog_reading import folio

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "reader_editions"))
from publish import compile_view


class CatalogReadingTest(unittest.TestCase):
    def test_keep_artwork_mixed_ending_and_uncertain_text(self):
        pages = ["Title", "", "Story\n\nTHE END\n\nLicense", "Sale", "Notes"]
        record = dict(book="sample", pages=5, sha256=hashlib.sha256(json.dumps(pages).encode()).hexdigest(),
                      ranges=[[1, 0, 0, "Edition metadata"], [3, 2, 2, "PG license"],
                              [4, 0, 0, "Publisher ads"], [5, 0, 0, "Notes"]])
        view, notes = compile_view(record, pages)
        self.assertEqual(view, {"skip": [1, 4, 5], "hide": {"3": [3, [2]]}})
        self.assertEqual(notes, {"Edition metadata": ["Title"], "PG license": ["License"], "Notes": ["Notes"]})
        with self.assertRaises(ValueError):
            compile_view(record, pages[::-1])

    def test_bookmarks_resolve_forward_then_clamp(self):
        self.assertEqual([folio(i, 7, [1, 3, 4, 7]) for i in range(1, 8)], [1, 1, 2, 2, 2, 3, 3])
        self.assertEqual(folio(5, 8, []), 5)
