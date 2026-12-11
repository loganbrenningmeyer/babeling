import unittest

from build_gutenberg_search import work_key


class EditionGroupingTests(unittest.TestCase):
    book = dict(id=1, title="The Whale: Volume I", authors=["A", "B"],
                languages=["en", "fr"], translators=["T"])

    def test_formatting_and_metadata_order_do_not_split_editions(self):
        edition = dict(self.book, id=2, title="THE-WHALE, volume  I",
                       authors=["B", "A"], languages=["fr", "en"])
        self.assertEqual(work_key(self.book), work_key(edition))

    def test_different_works_remain_separate(self):
        for change in [dict(title="The Whale: Volume II"), dict(title="The Whale: Volume I (abridged)"),
                       dict(authors=["A"]), dict(languages=["en"]), dict(translators=["U"]),
                       dict(translators=[])]:
            with self.subTest(change=change):
                self.assertNotEqual(work_key(self.book), work_key(dict(self.book, **change)))

    def test_incomplete_identity_does_not_merge(self):
        for field in ("title", "authors", "languages"):
            incomplete = dict(self.book, **{field: "" if field == "title" else []})
            self.assertNotEqual(work_key(incomplete), work_key(dict(incomplete, id=2)))
