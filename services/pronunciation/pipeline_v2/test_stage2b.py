import io
import sqlite3
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from fleet import clip

from .attempts import complete, dispatch
from .reuse import lookup, resolve
from .stage2b import SCHEMA


def receipt(job):
    return {
        "test": job["id"],
        "keys": [job["items"][0][:2]],
        "kind": job["kind"],
        "seed": job["seed"],
        "bad": [False],
        "token_limit": 2048,
        "batch": 1,
        "options": {"split": False},
    }


class Transactions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.db = sqlite3.connect(self.home / "test.db")
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)
        self.u = {"spoken": "Uma frase completa."}
        self.k = lookup("pt", "voice", ["image"], "passage", self.u)
        with self.db:
            self.db.execute(
                "insert into request(lookup,lang,voice,kind,prompt,state) values(?,'pt','voice','passage',?,'candidate')",
                (self.k, self.u["spoken"]),
            )
        f = io.BytesIO()
        sf.write(
            f,
            np.r_[np.sin(np.arange(20000) * 0.1) * 0.2, np.zeros(4000)],
            24000,
            format="WAV",
            subtype="PCM_16",
        )
        self.audio = f.getvalue()

    def test_retry(self):
        seeds = set()
        for outcome in ["retry", "retry", "quarantine"]:
            job = dispatch(self.db, 1)
            self.assertEqual(job, dispatch(self.db, 1))
            self.assertIs(job["split"], False)
            self.assertEqual(job["items"], [["voice", "1", "voice", self.u["spoken"]]])
            seeds.add(job["seed"])
            self.assertEqual(
                complete(self.db, self.home, job, receipt(job), b"bad"), outcome
            )
            with self.assertRaises(ValueError):
                complete(self.db, self.home, job, receipt(job), self.audio)
        self.assertEqual(len(seeds), 3)
        with self.assertRaises(ValueError):
            dispatch(self.db, 1)

    def test_tampering(self):
        job = dispatch(self.db, 1)
        with self.assertRaises(ValueError):
            complete(
                self.db, self.home, dict(job, split=True), receipt(job), self.audio
            )
        with self.assertRaises(ValueError):
            complete(
                self.db, self.home, job, dict(receipt(job), test="stale"), self.audio
            )
        metrics = receipt(job)
        metrics["options"]["split"] = True
        self.assertEqual(
            complete(self.db, self.home, job, metrics, self.audio), "retry"
        )

    def test_silma_format(self):
        with self.db:
            self.db.execute("update request set lang='ar'")
        job = dispatch(self.db, 1)
        m = receipt(job)
        del m["seed"], m["options"]
        self.assertEqual(complete(self.db, self.home, job, m, self.audio), "review")

    def test_reuse(self):
        job = dispatch(self.db, 1)
        self.assertEqual(
            complete(self.db, self.home, job, receipt(job), self.audio), "review"
        )
        (sha,) = self.db.execute("select master from request").fetchone()
        path = clip(self.home, sha)
        args = ("pt", "voice", "passage")
        self.assertIsNone(resolve({}, self.home, self.k, *args))
        choices = {self.k: (sha, *args, path.stat().st_size)}
        self.assertEqual(resolve(choices, self.home, self.k, *args), sha)
        self.assertIsNone(
            resolve(
                choices,
                self.home,
                lookup("pt", "voice", ["changed"], "passage", self.u),
                *args,
            )
        )
        self.assertNotEqual(
            self.k,
            lookup(
                "pt", "voice", ["image"], "passage", dict(self.u, target="different")
            ),
        )
        path.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            resolve(choices, self.home, self.k, *args)
