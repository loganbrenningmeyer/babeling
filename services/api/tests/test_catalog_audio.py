import base64
import gzip
import json
import os
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from api.services import catalog_audio as audio


def said(text):
    return sha256(text.encode()).hexdigest()[:8]


def frame(body):
    size = len(body) + 7
    return bytes([0xFF, 0xF1, 0x58, 0x40 | size >> 11, size >> 3 & 255, (size & 7) << 5, 0]) + body


class CatalogAudioTest(unittest.TestCase):
    """Page: "Don't go. Stay." with Don't = Do + n't, two sentences, one paragraph."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        clips = [b"".join(frame(b"%d-%d" % (n, i)) for i in range(5)) for n in range(4)]
        pack, spots = b"", []
        for clip in clips:
            spots.append([0, len(pack), len(clip), 5, sha256(clip).hexdigest()[:16]])
            pack += clip
        name = sha256(pack).hexdigest()
        path = self.root / f"catalog-audio/v1/packs/{name[:2]}/{name}.aac"
        path.parent.mkdir(parents=True)
        path.write_bytes(pack)
        self.page = dict(
            version=1, packs=[name], clips=spots,
            units=dict(w=[[0, 2, said("Don’t"), [said("Do"), said("n’t")]], [2, 3, said("go")], [4, 5, said("Stay")]],
                       s=[[0, 4, said("Don’t go.")], [4, 6, said("Stay.")]],
                       p=[[0, 6, said("Don’t go. Stay.")]]),
            voices={"a": dict(w=[0, 1, None], s=[[[2, 0, [[0, 2, 0, 40], [2, 3, 60, 90]]]], [[3, 0, [[4, 5, 0, 50]]]]],
                              p=[[0, 1]]),
                    "b": dict(w=[None, None, 1], s=[None, None], p=[None])})
        self.publish()

    def save(self, value):
        blob = gzip.compress(json.dumps(value).encode())
        sha = sha256(blob).hexdigest()
        (self.root / sha).write_bytes(blob)
        return dict(key=sha, sha256=sha)

    def publish(self):
        book = self.save(dict(version=1, pages={"en": {"3": self.save(self.page)}}))
        silence = base64.b64encode(frame(b"quiet")).decode()
        pin = self.save(dict(version=1, rate=24000, frame=1024, gap_ms=300, silence=silence,
                             voices={"en": ["a", "b"], "de": ["c"]}, books={"book": book}))
        env = patch.dict(os.environ, BABELING_CATALOG_AUDIO=str(self.root), CATALOG_AUDIO_RELEASE=json.dumps(pin))
        env.start()
        self.addCleanup(env.stop)
        for cached in (audio._store, audio._root, audio._book, audio._page, audio._clip):
            cached.cache_clear()
            self.addCleanup(cached.cache_clear)

    def ask(self, scope, tokens, text, voice=None):
        return audio.speech("book", 3, "en", scope, tokens, text, voice)

    def refused(self, *args):
        with self.assertRaises(audio.Unavailable) as caught:
            self.ask(*args)
        return str(caught.exception)

    def test_a_word_plays_with_or_without_its_punctuation(self):
        clip, timings = self.ask("word", (2, 4), "go.")
        self.assertIn(b"1-0", clip)
        self.assertEqual(timings[0]["tokens"], [0, 2])
        self.assertEqual(self.ask("word", (0, 2), "Don’t")[1][0]["tokens"], [0, 2])

    def test_a_piece_plays_the_whole_word_and_highlights_the_piece(self):
        clip, timings = self.ask("word", (1, 2), "n’t")
        self.assertIn(b"0-4", clip)
        self.assertEqual(timings[0]["tokens"], [0, 1])

    def test_changed_text_is_never_answered_with_the_wrong_recording(self):
        self.assertEqual(self.refused("word", (1, 2), "go"), "selection")
        self.assertEqual(self.refused("word", (2, 3), "went"), "selection")
        self.assertEqual(self.refused("word", (2, 5), "go. Stay"), "selection")
        self.assertEqual(self.refused("sentence", (0, 4), "Do go."), "selection")
        self.assertEqual(self.refused("sentence", (0, 3), "Don’t go."), "selection")

    def test_a_paragraph_joins_its_sentences_with_a_pause(self):
        clip, timings = self.ask("paragraph", (0, 6), "Don’t go. Stay.")
        self.assertLess(clip.index(b"2-4"), clip.index(b"quiet"))
        self.assertLess(clip.index(b"quiet"), clip.index(b"3-0"))
        self.assertEqual([t["tokens"] for t in timings], [[0, 2], [2, 3], [4, 5]])
        pause = clip.count(b"quiet")
        self.assertAlmostEqual(timings[2]["start"], (5 + pause) * 1024 / 24000, places=3)

    def test_another_voice_fills_a_gap_unless_one_was_chosen(self):
        self.assertIn(b"1-0", self.ask("word", (4, 5), "Stay")[0])
        self.assertEqual(self.refused("word", (4, 5), "Stay", "a"), "recording")
        self.assertEqual(self.refused("word", (4, 5), "Stay", "c"), "voice")

    def test_a_damaged_recording_is_unavailable(self):
        self.page["clips"][1][4] = "0" * 16
        self.publish()
        with self.assertLogs(audio.logger, "WARNING"):
            self.assertEqual(self.refused("word", (2, 3), "go"), "storage")

    def test_voices_lists_only_recorded_languages(self):
        self.assertEqual(audio.voices("book"), {"en": ["a", "b"]})
        self.assertEqual(audio.voices("other"), {})
        with patch.dict(os.environ):
            del os.environ["CATALOG_AUDIO_RELEASE"]
            self.assertEqual(audio.voices("book"), {})


if __name__ == "__main__":
    unittest.main()
