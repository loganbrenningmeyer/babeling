import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from . import pages

from .build import bare, page_manifest, text_hash
from .clips import FRAME, adts_frames, encode, prepare
from .units import RATE, cut_point, page_units

PANE = dict(words=["Do", "n’t", "go", ".", "Stay", "."], spaces=["", " ", "", " ", "", ""],
            parIds=[0] * 6, sentIds=[0, 0, 0, 0, 1, 1])


def unit(kind, lo, hi, voice="a", parts=()):
    return dict(lang="en", page=1, kind=kind, lo=lo, hi=hi, voice=voice, parts=list(parts))


class CutTest(unittest.TestCase):
    def at(self, *seconds):
        return [(round(a * RATE), round(b * RATE)) for a, b in seconds]

    def test_cut_is_the_middle_of_the_one_clear_pause(self):
        cut = cut_point(self.at((0.1, 0.2), (1.0, 1.4)), (0.5, 1.0), (1.2, 1.8))
        self.assertAlmostEqual(cut / RATE, 1.2)

    def test_no_cut_without_a_pause_or_between_two_alike(self):
        self.assertIsNone(cut_point(self.at((3, 4)), (0.5, 1.0), (1.2, 1.8)))
        self.assertIsNone(cut_point(self.at((0.9, 1.1), (1.2, 1.4)), (0.5, 1.0), (1.2, 1.8)))


class SpellingTest(unittest.TestCase):
    def test_audio_follows_the_spelling_and_positions_readers_see(self):
        from api.services.catalog_spelling import pane_digest

        pane = dict(words=["Come", "to", "-", "day", "."], spaces=[" ", "", "", "", ""], sentIds=[0] * 5,
                    parIds=[0] * 5, sentToWordIds={"0": list(range(5))}, parToWordIds={"0": list(range(5))},
                    sentToParIds={"0": 0}, parToSentIds={"0": [0]})
        row = dict(book="b", pane_sha=pane_digest(pane), edits=[[1, 4, "to-day", "today", 0, 0]])
        other = dict(pane, words=["Go", "to", "-", "day", "."])
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(pages, "SPELLING", Path(folder) / "edits.gz"):
            pages.SPELLING.write_bytes(gzip.compress(json.dumps(row).encode()))
            found = pages.modern("b", {("en", 1): pane, ("en", 2): other})
        self.assertEqual(found["en", 1]["words"], ["Come", "today", "."])
        self.assertEqual(found["en", 1]["sentToWordIds"], {"0": [0, 1, 2]})
        self.assertIs(found["en", 2], other)


class PageTest(unittest.TestCase):
    def test_a_paragraph_needs_every_sentence_in_its_voice(self):
        found = [unit("s", 0, 4), unit("s", 4, 6), unit("p", 0, 6), unit("s", 0, 4, "b"), unit("p", 0, 6, "b")]
        pages, counts = page_units(found, {("en", 1): PANE})
        self.assertEqual([u["voice"] for u in pages["en", 1] if u["kind"] == "p"], ["a"])
        self.assertEqual(counts["en", "paragraph missing a sentence"], 1)

    def test_manifest_names_the_pieces_of_a_split_word(self):
        part = ("v1", "f" * 64, 0, None, 0, [])
        word = unit("w", 0, 2, parts=[part]) | dict(text="Don’t", bits=[text_hash("Do"), text_hash("n’t")])
        clips = {("v1", "f" * 64, 0, -1): ("p" * 64, 0, 9, 2, 0, FRAME, "0" * 16)}
        page = page_manifest("book", "en", 1, [word], clips)
        self.assertEqual(page["units"]["w"], [[0, 2, text_hash("Don’t"), [text_hash("Do"), text_hash("n’t")]]])
        self.assertEqual(page["voices"]["a"]["w"], [0])

    def test_bare_matches_the_reader_service(self):
        self.assertEqual([bare(w) for w in ("«go», ", "n’t", "た。")], ["go", "n’t", "た"])


class EncodeTest(unittest.TestCase):
    def test_every_clip_opens_with_one_extra_frame(self):
        tone = np.sin(np.arange(RATE) * 0.1).astype("float32") * 0.2
        pieces = [prepare(tone, 0, len(tone))[0], prepare(tone, 0, RATE // 2)[0]]
        for piece, clip in zip(pieces, encode(pieces), strict=True):
            self.assertEqual(len(clip), -(-len(piece) // FRAME) + 1)
            self.assertEqual(adts_frames(b"".join(clip)), clip)


if __name__ == "__main__":
    unittest.main()
