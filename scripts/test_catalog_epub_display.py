import unittest
from unittest.mock import patch

from catalog_epub_display import Mismatch, clip_display, expected_pages


class CatalogDisplayTests(unittest.TestCase):
    def test_split_original_verse_keeps_only_its_own_text_ranges(self):
        block = {"text": "One two Three", "display": {"verse": True, "align": "left", "runs": [
            {"text": "One two", "italic": True}, {"text": "Three", "indent": 2, "breaks": 1},
        ]}}
        clipped = clip_display(block, 3, 11, True)
        self.assertEqual(clipped["runs"], [
            {"text": "two", "italic": True}, {"text": "Three", "indent": 2, "breaks": 1},
        ])
        self.assertEqual(clip_display(block, 0, 11, False), {"verse": True, "align": "left"})

    def test_continuation_does_not_repeat_first_line_indent(self):
        block = {"text": "One two", "display": {"paragraph": {"indent": "1.25em", "after": "tight"}}}
        self.assertEqual(clip_display(block, 0, 3, False)["paragraph"]["indent"], "1.25em")
        self.assertEqual(clip_display(block, 3, 6, False)["paragraph"], {"indent": "0", "after": "tight"})

    def test_hold_if_translated_paragraph_has_no_exact_source_range(self):
        physical = {"catalog_pages": [1], "blocks": [{"type": "text", "text": "Original"}]}
        pages = [(1, physical, [{"type": "text", "text": "Translation"}])]
        with patch("catalog_epub_display.edition_pages", return_value=pages), \
             patch("catalog_epub_display.paragraphs", return_value=["Other text"]):
            with self.assertRaisesRegex(Mismatch, "Source paragraph mismatch"):
                list(expected_pages(None, None, "fr", "en"))


if __name__ == "__main__":
    unittest.main()
