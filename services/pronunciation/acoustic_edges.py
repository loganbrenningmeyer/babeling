"""Screen both sides of shared clicks on the processed 24 kHz timeline."""

import argparse
import itertools
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from acoustic_first import BASE, RATE, align, records, require, storage, waveform
from registry import level


def locate(text, phrase):
    if text.count(phrase) != 1:
        return None
    a = text.index(phrase)
    b = a + len(phrase)
    spans = list(align.pattern.finditer(text))
    if any(w.start() < k < w.end() for w in spans for k in (a, b)):
        return None
    i = sum(w.end() <= a for w in spans)
    j = sum(w.start() < b for w in spans)
    return (i, j) if i < j else None


def boundary(energy, starts, i, duration):
    mark = starts[i]
    lo = max(mark - 0.32, starts[i - 1] + 0.045)
    hi = min(mark + 0.14, (starts[i + 1] if i + 1 < len(starts) else duration) - 0.045)
    a, b = int(np.ceil(lo * 200)), int(np.floor(hi * 200))
    gaps = (
        [
            (int(u + a), int(v + a))
            for u, v in level.runs(energy[a:b] < 10 ** (-4.5))
            if v - u >= 10
        ]
        if b > a
        else []
    )
    if not gaps:
        return {"hold": "no_clear_pause"}
    if len(gaps) > 1:
        return {"hold": "competing_pauses"}
    u, v = gaps[0]
    if v - u < 16:
        return {"hold": "short_pause"}
    # Signal in both adjacent words, with 40 ms quiet padding on both clicks.
    left = energy[max(round(starts[i - 1] * 200), u - 100) : u]
    right = energy[
        v : min(
            round((starts[i + 1] if i + 1 < len(starts) else duration) * 200), v + 100
        )
    ]
    if min(np.count_nonzero(side > 10 ** (-3.5)) for side in (left, right)) < 5:
        return {"hold": "weak_neighbor"}
    return {"sample": (u + v) * 60, "quiet_ms": (v - u) * 5}


def measure(x, marks, edges):
    raw = [r[0] for r in marks]
    raw[0] = 0.0
    if any(a > b for a, b in itertools.pairwise(raw)) or raw[-1] >= len(x) / RATE:
        return {"hold": "invalid_timeline"}
    y, starts = level.process(x, RATE, raw, level.OPTIONS)
    energy = np.mean(y[: len(y) // 120 * 120].reshape(-1, 120) ** 2, axis=1)
    points = [round(t * RATE) for t in starts]
    if not np.isfinite(y).all() or not np.any(energy > 10 ** (-3.5)):
        return {"hold": "weak_signal"}
    cuts = {
        str(i): boundary(energy, starts, i, len(y) / RATE)
        for i in edges
        if 0 < i < len(starts)
    }
    return {"samples": len(y), "points": points, "edges": cuts}


def evaluate(args):
    store, r, m, edges = args
    require(r["master"] == m["master"], "Master drift")
    if "error" in m:
        return {"job": r["job"], "hold": "master_or_alignment_error"}
    return {"job": r["job"], **measure(waveform(store, r), m["marks"], edges)}


def run(out, n):
    store = storage()
    jobs = {
        r["job"]: r for r in records(out / "jobs.jsonl") if r["state"] == "accepted"
    }
    edges = {j: set() for j in jobs}
    for r in records(BASE / "isolation.jsonl"):
        for q in r["receipts"]:
            j = q["job"]
            if j in jobs:
                edges[j].update(locate(jobs[j]["text"], r["text"]) or ())
    path = out / "processed.jsonl"
    done = {r["job"] for r in records(path)} if path.exists() else set()
    with (
        ProcessPoolExecutor(n) as pool,
        path.open("a") as f,
        (out / "marks.jsonl").open() as stream,
    ):
        while len(done) < len(jobs):
            batch = []
            while len(batch) < 96:
                pos = stream.tell()
                line = stream.readline()
                if not line.endswith("\n"):
                    stream.seek(pos)
                    break
                m = json.loads(line)
                j = m["job"]
                if j not in done:
                    batch.append((store, jobs[j], m, edges[j]))
            if not batch:
                time.sleep(3)
                continue
            for r in pool.map(evaluate, batch, chunksize=3):
                print(json.dumps(r), file=f, flush=True)
                done.add(r["job"])
            print(len(done))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    run(args.destination, args.workers)
