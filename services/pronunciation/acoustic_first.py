"""A.5.3 private acoustic audit. Source access is read-only."""

import argparse
import io
import json
from contextlib import closing
from datetime import UTC, datetime
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import soundfile as sf
from overlay_first import records
from registry import align_words as align
from repair_first import RUN, default, digest, require
from scipy.signal import resample_poly
from sentence_queue import readonly

BASE = default / "phase-a5-2"
PIN = "27dbb65df325c55d18277f75d7d3c0a7654bcc19249a1fcbbc228a8fe8ec60fa"
RATE = 24000


def freeze(out):
    require(digest((BASE / "manifest.json").read_bytes()) == PIN, "A.5.2 snapshot")
    m = json.loads((BASE / "manifest.json").read_text())
    wanted = {}
    for name in ("isolation.jsonl", "exact.jsonl"):
        require(digest((BASE / name).read_bytes()) == m["hashes"][name], "Input drift")
        for r in records(BASE / name):
            for j in r["receipts"]:
                wanted.setdefault(
                    j["job"],
                    (r["unit"], j["voice"], j["master"], r["location"][2], name),
                )
    with closing(readonly(default)) as db:
        db.execute("begin")
        stamp = datetime.now(UTC).isoformat()
        require(
            db.execute("select value from meta where key='signature'").fetchone()
            == (RUN,),
            "Wrong run",
        )
        items = {}
        for job, u, v, state, a, h, size, sec, l, t in db.execute(
            "select j.id,j.unit,j.voice,j.state,j.attempt,j.sha,j.bytes,j.seconds,u.lang,u.text from jobs j join units u on j.unit=u.id where u.kind='passage'"
        ):
            if job not in wanted:
                continue
            unit, voice, master, lang, origin = wanted[job]
            require(
                (unit, voice, lang) == (u, v, l) and (not master or master == h),
                "Changed receipt",
            )
            items[job] = {
                "job": job,
                "unit": u,
                "voice": v,
                "state": state,
                "attempt": a,
                "master": h,
                "size": size,
                "seconds": sec,
                "lang": l,
                "text": t,
                "origin": origin,
            }
    require(len(items) == len(wanted), "Missing receipt")
    out.mkdir()
    (out / "snapshot.json").write_text(
        json.dumps(
            {
                "stamp": stamp,
                "source": PIN,
                "model": digest(align.MODEL.read_bytes()),
                "publish": False,
            }
        )
    )
    with (out / "jobs.jsonl").open("w") as f:
        for job in wanted:
            print(json.dumps(items[job], ensure_ascii=False), file=f)


def waveform(store, r):
    h = r["master"]
    data = (store / h[:2] / h[2:4] / (h + ".flac")).read_bytes()
    if len(data) != r["size"] or digest(data) != h:
        raise ValueError("checksum")
    x, s = sf.read(io.BytesIO(data))
    if (
        s != RATE
        or x.ndim != 1
        or abs(len(x) / s - r["seconds"]) > 0.01
        or not np.isfinite(x).all()
        or np.max(abs(x)) < 0.001
    ):
        raise ValueError("signal")
    return x


def times(x, lang, text, model=None):
    import torch
    import whisper
    from whisper.timing import find_alignment
    from whisper.tokenizer import get_tokenizer

    if model is None:
        model = align.load()
    torch.set_num_threads(2)
    matches = list(align.pattern.finditer(text))
    if not matches or len(x) > 30 * RATE:
        raise ValueError("alignment_window")
    words = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        words.append(
            (" " if not i or text[m.start() - 1].isspace() else "")
            + text[m.start() : end].rstrip()
        )
    tokens = align.ReaderTokens(
        get_tokenizer(True, language=lang, task="transcribe"), words
    )
    wav = resample_poly(x, 2, 3).astype("float32")
    mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(wav))
    result = find_alignment(model, tokens, tokens.tokens, mel, len(wav) // 160)
    if len(result) != len(matches):
        raise ValueError("word_count")
    return [
        [
            round(float(w.start), 3),
            round(float(w.end), 3),
            round(float(w.probability), 4),
        ]
        for w in result
    ]


def examine(r):
    result = {"job": r["job"], "master": r["master"]}
    try:
        x = waveform(STORE, r)
        result["samples"] = len(x)
        result["marks"] = times(x, r["lang"], r["text"])
    except (OSError, ValueError, RuntimeError) as e:
        result["error"] = str(e)[:160]
    return result


def init(store):
    global STORE
    STORE = store


def storage():
    with closing(readonly(default)) as db:
        return Path(
            db.execute("select value from meta where key='store'").fetchone()[0]
        )


def scan(out, n):
    dest = out / "marks.jsonl"
    done = {r["job"] for r in records(dest)} if dest.exists() else set()
    work = [
        r
        for r in records(out / "jobs.jsonl")
        if r["state"] == "accepted" and r["job"] not in done
    ]
    print(len(work), "remaining")
    with (
        get_context("spawn").Pool(n, initializer=init, initargs=(storage(),)) as pool,
        dest.open("a") as f,
    ):
        for i, r in enumerate(pool.imap_unordered(examine, work, chunksize=6)):
            print(json.dumps(r), file=f, flush=True)
            if i % 300 == 0:
                print(i, datetime.now(UTC), r.get("error", ""))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    p.add_argument("--workers", type=int, default=5)
    args = p.parse_args()
    if not args.destination.exists():
        freeze(args.destination)
    scan(args.destination, args.workers)
