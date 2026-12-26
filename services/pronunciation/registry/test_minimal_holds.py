import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import minimal_holds as mh
import process_keyed as keyed
import quality

p = mh.p
ref = ("original", 1, "hash")
voice = "itITf-v5"
text = "Uno. Due."


class PlaybackTests(unittest.TestCase):
    def test_retry_only_empty(self):
        jobs = [(ref, voice, text), (("original", 2, "other"), voice, "A")]
        provider = object.__new__(keyed.KeyedProvider)
        with patch.object(
            keyed.Provider,
            "run_batch",
            side_effect=[({}, {"hash": [], "other": [1]}), ({}, {"hash": [2]})],
        ) as run:
            self.assertEqual(
                provider.run_batch("mac", "itIT", jobs)[1], {"hash": [2], "other": [1]}
            )
            self.assertEqual(run.call_args_list[-1].args[-1], jobs[:1])

    def test_missing_corrupt(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(p.review, "stores", {"original": Path(d)}, create=True),
        ):
            with self.assertRaisesRegex(ValueError, "missing_media"):
                mh.source(ref)
            f = Path(d) / "ha/sh/hash.flac"
            f.parent.mkdir(parents=True)
            f.write_bytes(b"wrong bytes")
            with self.assertRaisesRegex(ValueError, "corrupt_media"):
                mh.source(ref)

    def test_whisper_after_empty(self):
        with (
            patch.object(p, "provider") as provider,
            patch.object(mh.oa, "timeline", return_value="line") as tl,
        ):
            provider.get.return_value = (None, "missing_output")
            self.assertEqual(mh.choose_timeline(ref, voice, text), (mh.oa.W, "line"))
            tl.assert_called_once_with(ref, voice, text, mh.oa.W)

    def test_no_alignment_only_whole(self):
        row = {
            "voice": voice,
            "location": [None, None, "it"],
            "sentences": [
                {
                    "state": "needs_isolation",
                    "parent": ref,
                    "text": "Uno.",
                    "tokens": [0, 1],
                },
                {
                    "state": "process",
                    "take": ref,
                    "text": "Different",
                    "tokens": [0, 2],
                },
            ],
            "paragraph": {"state": "process", "take": ref, "tokens": [0, 2]},
        }
        errors = {}
        with (
            patch.object(p, "texts", {ref: text}, create=True),
            patch.dict(p.voices, {ref: voice}),
            patch.object(mh, "source"),
            patch.object(p, "provider") as provider,
            patch.object(mh.oa, "timeline", side_effect=ValueError("word_count")),
            patch.object(p, "process", return_value=([1], [])),
            patch.object(
                p.build, "encode", return_value={"starts": [0], "samples": 20}
            ),
            patch.object(quality, "media", return_value=None),
        ):
            provider.get.return_value = None
            clips = mh.aligned_items(row, errors)
            self.assertEqual(
                errors, {0: "missing_split_alignment", 1: "wrong_transcript"}
            )
            self.assertEqual(
                quality.assess(row["paragraph"], {"clips": [clips[2]]}, "paragraph"),
                ("verified", "whole"),
            )

    def test_fallback_cut_trims_new_edges(self):
        rate = p.RATE
        t = p.np.arange(rate) / rate
        tone = 0.2 * p.np.sin(2 * p.np.pi * 220 * t)
        y = p.np.r_[p.np.zeros(rate // 2), tone, p.np.zeros(rate // 2)]
        ev = {"edges": {"1": {"sample": len(y)}}}
        line = (y, y, [(0.5, 1.5, 1), (2.0, 2.5, 1)], [0, len(y)], "clock")
        encoded = []
        with (
            patch.object(p, "locate", return_value=(0, 1)),
            patch.object(p, "measure", return_value=ev),
            patch.object(p, "OUT", Path("."), create=True),
            patch.object(
                p.build,
                "encode",
                side_effect=lambda out, x, starts: encoded.append(x) or {},
            ),
        ):
            item = {"state": "needs_isolation", "text": "Uno.", "tokens": [0, 1]}
            mh.coarse(item, ref, text, line, "short_pause")
        # 0.5 s of silence on each side shrinks to the usual 80 and 120 ms.
        self.assertAlmostEqual(len(encoded[0]) / rate, 1.2, delta=0.03)

    def test_bad_onset_still_trims_silence(self):
        rate = p.RATE
        tone = 0.2 * p.np.sin(2 * p.np.pi * 220 * p.np.arange(rate) / rate)
        y = p.np.r_[p.np.zeros(rate // 2), tone, p.np.zeros(rate // 2)]
        # The second onset sits in the leading silence, ahead of the speech.
        line = (y, y, [(0, 0.1, 1)] * 3, [0, rate // 10, len(y)], "clock")
        encoded = []
        with (
            patch.object(p, "locate", return_value=(0, 2)),
            patch.object(p, "measure", return_value={"edges": {"2": {"sample": len(y)}}}),
            patch.object(p, "OUT", Path("."), create=True),
            patch.object(
                p.build,
                "encode",
                side_effect=lambda out, x, starts: encoded.append(x) or {},
            ),
        ):
            item = {"state": "needs_isolation", "text": "Uno. Due.", "tokens": [0, 2]}
            mh.coarse(item, ref, text, line, "short_pause")
        self.assertAlmostEqual(len(encoded[0]) / rate, 1.2, delta=0.03)

    def run_pair(self, whisper_onset):
        """Two cuts from one recording, with an estimated edge between them."""
        row = {
            "voice": voice,
            "location": [None, None, "it"],
            "sentences": [
                {"state": "needs_isolation", "parent": ref, "text": t, "tokens": [k, k + 1]}
                for k, t in enumerate(("Uno.", "Due."))
            ],
            "paragraph": {"state": "blocked"},
        }
        mfa = (None, None, [(0, 0.3, 1), (0.5, 0.9, 1)], [0, 1], "mfa clock")
        other = (None, None, [(0, 0.3, 1), (whisper_onset, 2.0, 1)], [0, 1], "other")
        evidence = {"edges": {"1": {"hold": "no_clear_pause"}}}
        with (
            patch.object(p, "texts", {ref: text}, create=True),
            patch.dict(p.voices, {ref: voice}),
            patch.object(mh, "source"),
            patch.object(mh, "choose_timeline", return_value=(mh.oa.M, mfa)),
            patch.object(mh.oa, "timeline", return_value=other),
            patch.object(p, "measure", return_value=evidence),
            patch.object(mh.oa, "render", side_effect=ValueError("no_clear_pause")),
            patch.object(mh, "coarse", return_value={"bounds": None}) as cut,
        ):
            clips = mh.aligned_items(row, {})
        return clips, cut, mfa, other

    def test_disagreement_moves_every_cut_to_whisper(self):
        clips, cut, _, other = self.run_pair(1.2)
        self.assertEqual({c["aligner"] for c in clips.values()}, {mh.oa.W})
        self.assertTrue(all(c.args[3] is other for c in cut.call_args_list))

    def test_agreement_keeps_mfa(self):
        clips, cut, mfa, _ = self.run_pair(0.8)
        self.assertEqual({c["aligner"] for c in clips.values()}, {mh.oa.M})
        self.assertTrue(all(c.args[3] is mfa for c in cut.call_args_list))

    def fallback(self, reason, reader):
        rate = p.RATE
        tone = 0.2 * p.np.sin(2 * p.np.pi * 220 * p.np.arange(rate * 2) / rate)
        y = p.np.r_[p.np.zeros(rate // 2), tone, p.np.zeros(rate // 2)]
        # Speech from 0.5 s. "Due" starts at 1.5 s of the recording.
        line = (y, y, [(0.5, 1.4, 1), (1.5, 2.4, 1), (2.6, 3, 1)], [0, rate * 3 // 2, len(y)], "c")
        row = {"words": [{"tokens": [k, k + 1], "text": t} for k, t in enumerate(reader)]}
        with (
            patch.object(p, "locate", return_value=(0, 2)),
            patch.object(p, "measure", return_value={"edges": {"2": {"sample": len(y)}}}),
            patch.object(p, "OUT", Path("."), create=True),
            patch.object(p.build, "encode", side_effect=lambda out, x, s: {"starts": s}),
        ):
            item = {"state": "needs_isolation", "text": "Uno. Due.", "tokens": [0, 2]}
            return mh.coarse(item, ref, text, line, reason, row)

    def test_fallback_keeps_word_highlighting(self):
        clip = self.fallback("short_pause", ("Uno", "Due"))
        self.assertFalse(clip["coarse"])
        self.assertEqual(clip["tokens"], [[0, 1], [1, 2]])
        # The 0.5 s lead shrinks to 80 ms, and the second cue moves with it.
        self.assertAlmostEqual(clip["starts"][1] / p.RATE, 1.08, delta=0.03)

    def test_token_mismatch_highlights_whole_clip(self):
        for reason, reader in (("token_mismatch", ("Uno", "Due")), ("short_pause", ("Uno", "Tre"))):
            clip = self.fallback(reason, reader)
            self.assertEqual((clip["coarse"], clip["starts"]), (True, [0]))

    def test_advisory_pause(self):
        ev = {"edges": {"1": {"hold": "competing_pauses"}}}
        edge = mh.fallback_edge(1, ev, [0, 12000], [(0, 0.3, 1), (0.5, 0.8, 1)], 24000)
        self.assertEqual(edge["sample"], 9600)
        self.assertEqual(edge["warning"], "competing_pauses")
        self.assertNotIn("hold", edge)
