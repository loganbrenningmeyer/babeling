import io
import textwrap
import unittest

import numpy as np
import soundfile as sf

from worker import japanese_cap, word_cap

from .attempts import inspect_audio
from .limits import qwen_budget
from .pt_worker import worker_source
from .reuse import key, lookup


def wav(n):
    b = io.BytesIO()
    sf.write(b, np.full(int(n * 24000), 1000, dtype="int16"), 24000, format="WAV")
    return b.getvalue()


class PassageBudget(unittest.TestCase):
    def test_limits(self):
        for lang, n in (("pt", 5), ("pt", 1499), ("ko", 900), ("ja", 674)):
            text = "a" * n
            self.assertEqual(qwen_budget(lang, text)["max_new_tokens"], 2048)
            # A new recipe must never match a take made under the old cap.
            for version in ("whole-v2-1", "whole-v2-pt-1280"):
                self.assertNotEqual(
                    lookup(lang, "v", {}, "passage", {"spoken": text}),
                    key(version, lang, "v", {}, "passage", text, None, None),
                )
        self.assertFalse(qwen_budget("pt", "a" * 1500)["fits"])
        # Words and SILMA requests are unaffected.
        for lang, kind in (("pt", "word"), ("ja", "word"), ("ar", "passage")):
            self.assertEqual(
                lookup(lang, "v", {}, kind, {"spoken": "a"}),
                key("whole-v2-1", lang, "v", {}, kind, "a", None, None),
            )

    def test_worker(self):
        source = worker_source()
        compile(source, "worker.py", "exec")
        # Run the patched cap selection itself, including the Japanese branch.
        a = source.index("        cap = word_cap(")
        b = source.index("        # Only the final isolated passage retry")
        code = compile(textwrap.dedent(source[a:b]), "cap", "exec")

        def cap(word, japanese, label="job"):
            scope = {
                "word": word,
                "label": label,
                "opts": {},
                "items": [["v", "1", "v", "a" * 20]],
                "refs": {"v": [0, 0, "Japanese" if japanese else "Korean"]},
                "word_cap": word_cap,
                "japanese_cap": japanese_cap,
            }
            exec(code, scope)
            return scope["cap"]

        for japanese in (False, True):
            self.assertEqual(cap(False, japanese), 2048)
            self.assertLess(cap(True, japanese), 200)
            self.assertLess(cap(False, japanese, "warmup"), 200)

    def test_runaway(self):
        for lang, extra in (("ko", {}), ("pt", {}), ("ja", {"temperature": 0.55})):
            job = {
                "kind": "passage",
                "items": [["v", "1", "v", "x" * 20]],
                "seed": 1,
                "attempt": 0,
            }
            metrics = {
                "seed": 1,
                "options": {"split": False},
                "bad": [False],
                "token_limit": 2048,
                "batch": 1,
            } | extra
            self.assertEqual(inspect_audio(lang, job, wav(5), metrics)[0], "")
            self.assertEqual(
                inspect_audio(lang, job, wav(60), metrics)[0], "implausibly long"
            )

    def test_receipts(self):
        job = {
            "kind": "passage",
            "items": [["v", "1", "v", "x" * 900]],
            "seed": 1,
            "attempt": 0,
        }
        metrics = {
            "seed": 1,
            "options": {"split": False},
            "bad": [False],
            "token_limit": 2048,
            "batch": 1,
        }

        raw = wav(84)
        self.assertFalse(inspect_audio("pt", job, raw, metrics)[0])
        for change in [
            {"token_limit": 1280},
            {"batch": 2},
            {"options": {"split": True}},
        ]:
            self.assertTrue(inspect_audio("pt", job, raw, metrics | change)[0])
        self.assertFalse(inspect_audio("pt", job, wav(130), metrics)[0])
        self.assertFalse(inspect_audio("ko", job, raw, metrics)[0])
        self.assertEqual(
            inspect_audio("pt", job, wav(163.75), metrics)[0], "near token limit"
        )
        # Historical trial receipts still check against their own cap.
        old = metrics | {"token_limit": 1280}
        self.assertFalse(inspect_audio("pt", job, raw, old, 1280)[0])
        self.assertTrue(inspect_audio("pt", job, wav(102.3), old, 1280)[0])
