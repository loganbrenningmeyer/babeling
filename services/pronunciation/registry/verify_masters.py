"""Snapshot completed campaigns privately and validate accepted FLACs before staging."""

import io
import sqlite3
import time
from contextlib import closing
from multiprocessing import get_context
from pathlib import Path

import soundfile as sf

import catalog

HOME = catalog.ROOT / "outputs/audio-registry/consolidated"
SOURCES = {
    "original": catalog.default,
    "sentence-v1": catalog.default.parent / "audio-sentence-24",
}


def verify(item):
    path, sha, size, duration = item
    data = path.read_bytes()
    if len(data) != size or catalog.digest(data) != sha:
        raise ValueError(f"Invalid digest or size: {path}")
    with sf.SoundFile(io.BytesIO(data)) as audio:
        if (
            audio.format != "FLAC"
            or audio.samplerate != 24000
            or audio.channels != 1
            or not audio.frames
            or abs(audio.frames / 24000 - duration) > 0.01
        ):
            raise ValueError(f"Format or duration: {path}")
        samples = audio.buffer_read(audio.frames, dtype="int16")
        if len(samples) != 2 * audio.frames:
            raise ValueError(f"Incomplete decode: {path}")
        return sha, size, audio.frames


def snapshot(folder, dest):
    if dest.exists():
        return
    tmp = dest.with_suffix(".tmp")
    with (
        closing(
            sqlite3.connect((folder / "queue.db").as_uri() + "?mode=ro", uri=True)
        ) as src,
        closing(sqlite3.connect(tmp)) as dst,
    ):
        src.backup(dst)
        if dst.execute("pragma quick_check").fetchone() != ("ok",):
            raise ValueError("Snapshot damaged")
        dst.execute("pragma journal_mode=delete")
    tmp.replace(dest)


def read(folder, scope):
    return sqlite3.connect((folder / (scope + ".db")).as_uri() + "?mode=ro", uri=True)


def tasks(folder, done):
    for scope in SOURCES:
        with closing(read(folder, scope)) as db:
            store = Path(
                db.execute("select value from meta where key='store'").fetchone()[0]
            )
            for h, n, s in db.execute(
                "select sha,bytes,seconds from jobs where state='accepted' order by sha"
            ):
                if h not in done:
                    yield store / h[:2] / h[2:4] / (h + ".flac"), h, n, s


def run(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for scope, source in SOURCES.items():
        snapshot(source, folder / (scope + ".db"))
    log = folder / "verified.tsv"
    done = {line.split()[0] for line in log.open()} if log.exists() else set()
    start = time.time()
    with get_context("spawn").Pool(6) as pool, log.open("a") as f:
        for i, row in enumerate(
            pool.imap_unordered(verify, tasks(folder, done), chunksize=128), 1
        ):
            print(*row, sep="\t", file=f)
            if i % 25000 == 0:
                f.flush()
                print(i, round(time.time() - start, 1))
    print("verified", i if "i" in locals() else 0)


if __name__ == "__main__":
    run(HOME)
