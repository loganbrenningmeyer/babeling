"""Verify the private receipt snapshots and inventory raw 5 ms quiet runs."""

import hashlib
import io
import json
import os
import sqlite3
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf

HOME = Path(__file__).resolve().parents[3] / "outputs/audio-registry/consolidated"
OUT = HOME / "migration21"


def db(name):
    return sqlite3.connect((HOME / name).as_uri() + "?mode=ro", uri=True)


def jobs():
    for campaign in ("original", "sentence-v1"):
        con = db(campaign + ".db")
        store = con.execute("select value from meta where key='store'").fetchone()[0]
        for j, h, n, d, k in con.execute(
            "select id,sha,bytes,seconds,kind from jobs where state='accepted' order by kind,id"
        ):
            yield store, campaign, j, h, n, d, k


def verify(job):
    store, c, j, h, n, d, k = job
    p = Path(store) / h[:2] / h[2:4] / (h + ".flac")
    try:
        b = p.read_bytes()
        if len(b) != n or hashlib.sha256(b).hexdigest() != h:
            raise ValueError("digest")
        with sf.SoundFile(io.BytesIO(b)) as f:
            if f.channels != 1 or f.samplerate != 24000 or f.format != "FLAC":
                raise ValueError("format")
            x = f.read(dtype="float32")
            if len(x) != f.frames or abs(len(x) / 24000 - d) > 0.01:
                raise ValueError("duration")
        if np.max(np.abs(x)) < 0.001 or np.count_nonzero(np.abs(x) > 0.006) < 2040:
            raise ValueError("signal")
        gaps = []
        if k == "passage":
            e = np.mean(x[: len(x) // 120 * 120].reshape(-1, 120) ** 2, axis=1)
            runs = np.flatnonzero(np.diff(np.r_[False, e < 10**-4.5, False])).reshape(
                -1, 2
            )
            gaps = (runs[runs[:, 1] - runs[:, 0] >= 16] * 120).tolist()
        return [c, j, h, len(x), gaps, None]
    except (ValueError, OSError, RuntimeError) as ex:
        return [c, j, h, 0, [], str(ex)]


if __name__ == "__main__":
    os.umask(0o077)
    OUT.mkdir(exist_ok=True)
    path = OUT / "media.jsonl"
    done = (
        {(r[0], r[1]) for r in map(json.loads, path.open())} if path.exists() else set()
    )
    with ProcessPoolExecutor(6) as pool, path.open("a") as f:
        for i, row in enumerate(
            pool.map(verify, (j for j in jobs() if j[1:3] not in done), chunksize=80)
        ):
            print(json.dumps(row, separators=(",", ":")), file=f)
            if i % 20000 == 0:
                print(i, flush=True)
