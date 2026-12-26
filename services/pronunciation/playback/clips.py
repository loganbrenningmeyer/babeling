"""Encode recordings into packs of AAC frames that the reader service can join.

One encoder run covers many clips. Every clip starts on a frame boundary, so its
frames can be cut out of the stream and played alone or after another clip. A
stored clip opens with one frame of silence, which gives the decoder its history.
"""

import hashlib
import sqlite3
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import soundfile as sf

from .units import RATE, recording

FRAME = 1024
DELAY = 2112  # AudioToolbox encoder delay in samples
HEAD = -DELAY % FRAME
BITRATE = "48k"
SPEECH_DB = -22
PEAK = 0.85
PACK_SECONDS = 1200
BLOCK = RATE // 100


def blocks(x):
    return np.pad(x, (0, -len(x) % BLOCK)).reshape(-1, BLOCK)


def gain(x):
    """One constant factor that brings the spoken parts to a common level."""
    power = 10 * np.log10((blocks(x) ** 2).mean(1) + 1e-12)
    voiced = power[power > np.percentile(power, 95) - 24]
    level = 10 * np.log10(np.mean(10 ** (voiced / 10)))
    return min(10 ** ((SPEECH_DB - level) / 20), PEAK / max(1e-6, np.abs(x).max()))


def trim(x):
    """Samples to drop from each end: silence beyond a short breath of room."""
    b = blocks(x)
    loud = np.flatnonzero(((b ** 2).mean(1) > 10 ** (-5.0)) | (np.abs(b).max(1) > 0.01))
    if not len(loud):
        return 0, len(x)
    return max(0, (loud[0] - 6) * BLOCK), min(len(x), (loud[-1] + 16) * BLOCK)


def prepare(x, start, end):
    """The stretch to encode and how many samples were trimmed from its start."""
    y = x[start:end] * gain(x)
    lead, stop = trim(y)
    y = y[lead:stop].copy()
    fade = min(96, len(y) // 4)
    if fade and start + lead > 0:
        y[:fade] *= np.linspace(0, 1, fade)
    if fade and (start + stop) < len(x):
        y[-fade:] *= np.linspace(1, 0, fade)
    return y.astype("<f4"), int(lead)


def adts_frames(data):
    out, at = [], 0
    while at < len(data):
        if data[at] != 0xFF or data[at + 1] & 0xF6 != 0xF0:
            raise ValueError("Not an AAC frame")
        size = (data[at + 3] & 3) << 11 | data[at + 4] << 3 | data[at + 5] >> 5
        out.append(data[at:at + size])
        at += size
    return out


def encode(pieces):
    """AAC frames for each piece, from one encoder run."""
    stream, starts, at = [np.zeros(HEAD + FRAME, "<f4")], [], HEAD + FRAME
    for piece in pieces:
        starts.append((at + DELAY) // FRAME)
        padded = np.pad(piece, (0, -len(piece) % FRAME + 2 * FRAME))
        stream.append(padded)
        at += len(padded)
    stream.append(np.zeros(4 * FRAME, "<f4"))
    done = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0",
         "-c:a", "aac_at", "-b:a", BITRATE, "-f", "adts", "pipe:1"],
        input=np.concatenate(stream).astype("<f4").tobytes(), stdout=subprocess.PIPE, check=True)
    frames = adts_frames(done.stdout)
    out = []
    for piece, first in zip(pieces, starts):
        count = -(-len(piece) // FRAME)
        clip = frames[first - 1:first + count]
        if len(clip) != count + 1:
            raise ValueError("Encoder returned too few frames")
        out.append(clip)
    return out


def silent_frame():
    return encode([np.zeros(8 * FRAME, "<f4")])[0][5]


def make_pack(items):
    """items: [(store, sha, start, end)]. Returns the pack and one row per clip."""
    pieces, leads, last, x = [], [], None, None
    for store, sha, start, end in items:
        if (store, sha) != last:
            x, rate = sf.read(recording(store, sha), dtype="float32")
            if rate != RATE or x.ndim != 1:
                raise ValueError(f"Unexpected audio format: {sha}")
            last = store, sha
        piece, lead = prepare(x, start, len(x) if end is None else end)
        pieces.append(piece)
        leads.append(lead)
    data, out = bytearray(), []
    for item, piece, lead, frames in zip(items, pieces, leads, encode(pieces)):
        blob = b"".join(frames)
        out.append((*item, len(data), len(blob), len(frames), lead, len(piece),
                    hashlib.sha256(blob).hexdigest()[:16]))
        data += blob
    return bytes(data), out


def pack_key(sha):
    return f"catalog-audio/v1/packs/{sha[:2]}/{sha}.aac"


def save_pack(root, items):
    data, found = make_pack(items)
    sha = hashlib.sha256(data).hexdigest()
    path = root / pack_key(sha)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(data)
    temporary.rename(path)
    return sha, found


class Library:
    """Which clips are already encoded. A rerun adds only what is missing."""

    def __init__(self, root):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(root / "clips.db")
        self.db.execute(
            """create table if not exists clips(store text,sha text,start int,stop int,pack text,at int,
            bytes int,frames int,lead int,samples int,digest text,primary key(store,sha,start,stop)) without rowid""")

    def known(self):
        return {r[:4]: r[4:] for r in self.db.execute("select * from clips")}

    def add(self, wanted, seconds, workers=8, report=print):
        """wanted: clip keys in reading order; stop -1 means the end of the file."""
        have = self.known()
        missing = [k for k in dict.fromkeys(wanted) if k not in have]
        packs, now, size = [], [], 0.0
        for key in missing:
            now.append(key)
            size += seconds(key)
            if size >= PACK_SECONDS:
                packs.append(now)
                now, size = [], 0.0
        if now:
            packs.append(now)
        report(f"{len(missing)} clips to encode in {len(packs)} packs")
        with ProcessPoolExecutor(workers) as pool:
            jobs = [pool.submit(save_pack, self.root, [(*k[:3], None if k[3] < 0 else k[3]) for k in p])
                    for p in packs]
            for n, job in enumerate(as_completed(jobs), 1):
                sha, found = job.result()
                with self.db:
                    self.db.executemany("insert into clips values(?,?,?,?,?,?,?,?,?,?,?)", [
                        (*r[:3], -1 if r[3] is None else r[3], sha, *r[4:]) for r in found])
                if n % 50 == 0 or n == len(jobs):
                    report(f"{n}/{len(jobs)} packs")
        return self.known()
