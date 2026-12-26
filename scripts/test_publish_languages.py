import os
import unittest
from unittest import mock

import publish_languages as p

SLOTS = [[0, 0], [0, 1], [3, 7]]  # Paragraph 1 is hidden, so IDs have a gap.


def compact(words, spaces, ends):
    return dict(words=words, spaces=spaces, ends=ends)


class PaneTest(unittest.TestCase):
    def test_new_pane_keeps_published_paragraph_and_sentence_ids(self):
        pane = p.new_pane(compact(["猫", "犬", "鳥"], ["", "\n\n", ""], [1, 2, 3]), SLOTS)
        self.assertEqual(pane["sentIds"], [0, 1, 7])
        self.assertEqual(pane["parIds"], [0, 0, 3])
        self.assertEqual(pane["parToSentIds"], {"0": [0, 1], "3": [7]})
        self.assertEqual(pane["parToWordIds"], {"0": [0, 1], "3": [2]})
        self.assertEqual(p.pane_text(pane), "猫犬\n\n鳥")

    def test_links_move_from_compact_to_published_word_positions(self):
        # The published pane has a hidden two-word paragraph between sentences 1 and 7.
        published = dict(words=["A", "B", "x", "y", "C"],
                         sentToWordIds={"0": [0], "1": [1], "7": [4]})
        ids = p.full_indices(compact(["A", "B", "C"], ["", "", ""], [1, 2, 3]), published, SLOTS)
        self.assertEqual(ids, [0, 1, 4])
        data = p.alignment({"words": []}, {"words": []}, [[2, 0], [2, 1]], ids, range(3), 5)
        self.assertEqual(data["align"], {"srcToTgt": {"4": [0, 1]}, "tgtToSrc": {"0": [4], "1": [4]}})
        self.assertEqual(p.reverse(data)["align"]["srcToTgt"], {"0": [4], "1": [4]})

    def test_a_changed_published_sentence_is_refused(self):
        published = dict(words=["A", "Z"], sentToWordIds={"0": [0], "1": [1]})
        with self.assertRaisesRegex(ValueError, "changed"):
            p.full_indices(compact(["A", "B"], ["", ""], [1, 2]), published, SLOTS[:2])


class DatasetTest(unittest.TestCase):
    def test_a_small_dataset_fills_in_pages_but_never_replaces_one(self):
        parts = {"full": {"b": {2: "two"}}, "extra": {"b": {1: "one"}, "c": {1: "c"}}, "again": {"b": {2: "x"}}}
        with mock.patch.object(p, "load_folder", lambda folder, books: parts[folder]):
            self.assertEqual(p.load_dataset(["full", "extra"], None), {"b": {2: "two", 1: "one"}, "c": {1: "c"}})
            with self.assertRaisesRegex(ValueError, "same page"):
                p.load_dataset(["full", "again"], None)


class ControlTest(unittest.TestCase):
    def test_a_control_character_is_replaced_without_moving_words(self):
        clean = [p.CONTROL.sub("\u200b", text) for text in ("\x00", "a\x07b", "line\n", "tab\t")]
        self.assertEqual(clean, ["\u200b", "a\u200bb", "line\n", "tab\t"])


class BlockTest(unittest.TestCase):
    def test_paragraphs_take_published_layout_and_images_keep_their_place(self):
        template = [
            dict(block_type="text", tag="h2", display={"align": "center", "runs": [{"text": "I"}]}),
            dict(block_type="text", tag="p", display=None),  # Hidden paragraph.
            dict(block_type="image", document_image_id=9),
            dict(block_type="text", tag="p", display={"runs": [{"text": "x"}]}),
        ]
        page = dict(slots=[[0, 0], [2, 1]],
                    panes={"ja": compact(["一", "猫"], ["\n\n", ""], [1, 2])})
        blocks = p.new_blocks(page, "ja", template, [0, 1, 2])
        self.assertEqual([b["block_type"] for b in blocks], ["text", "image", "text"])
        self.assertEqual((blocks[0]["tag"], blocks[0]["display"]), ("h2", {"align": "center"}))
        self.assertEqual((blocks[2]["text"], blocks[2]["display"]), ("猫", None))

    def test_a_page_without_aligned_text_keeps_only_its_images(self):
        template = [dict(block_type="image", document_image_id=9)]
        self.assertEqual(p.new_blocks(None, "ko", template, []), template)


class ActivateTest(unittest.TestCase):
    def test_a_release_without_the_new_languages_is_refused_before_any_change(self):
        db = mock.MagicMock()
        db.get.return_value = mock.Mock(build_signature="b", catalog_release="old")
        with self.assertRaisesRegex(ValueError, "lacks"):
            p.activate_book(db, "book", dict(build="b", release="new", languages=["en"]))
        with self.assertRaisesRegex(ValueError, "another build"):
            p.activate_book(db, "book", dict(build="other", release="new"))
        self.assertEqual(db.get.return_value.catalog_release, "old")

    def test_spelling_moves_with_the_release_and_a_third_release_is_refused(self):
        db = mock.MagicMock()
        row = db.get.return_value = mock.Mock(build_signature="b", catalog_release="old")
        db.scalars.return_value = p.NEW
        pin = dict(build="b", release="new", sha256="n", languages=p.NEW, replaces=dict(release="old", sha256="o"))
        with mock.patch.object(p, "add_pairs", return_value=52):
            db.execute.return_value.rowcount = 7
            self.assertEqual(p.activate_book(db, "book", pin)["spelling"], 7)
            self.assertEqual(db.execute.call_args.args[1], {"new": "n", "old": "o"})
            row.catalog_release = "third"
            with self.assertRaisesRegex(ValueError, "Another release"):
                p.activate_book(db, "book", pin)


class GuardTest(unittest.TestCase):
    def test_the_live_database_needs_an_explicit_flag(self):
        for url in ("postgresql+psycopg://u:secret@127.0.0.1:15432/x", "postgresql+psycopg://u@host/railway"):
            with self.assertRaisesRegex(ValueError, "live"):
                p.guard(url, False)
            self.assertNotIn("secret", p.guard(url, True))


if __name__ == "__main__":
    unittest.main()
