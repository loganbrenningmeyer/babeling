"""Offline, additive comparison of strict Whisper rescue and cue-only relaxation."""

import json
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

from offline_alignment import M, need, rescue
from whisper_hold_trial import CACHE, OUT, a, inputs, ir, p, sources


def init():
    global model
    ir.init(OUT)
    model = p.digest(p.align.MODEL.read_bytes())


@lru_cache(8)
def timeline(ref, voice, text, method):
    c, _, h = ref
    path = p.review.stores[c] / h[:2] / h[2:4] / (h + ".flac")
    need(p.digest(path.read_bytes()) == h, "master drift")
    x, s = p.sf.read(path)
    need(s == p.RATE, "rate drift")
    if method == M:
        marks = p.provider.get(h, voice, text)[0]
    else:
        data = json.loads((CACHE / (h + ".json")).read_bytes())
        need(data["id"] == p.catalog.key(ref, voice, text, model), "wrong master")
        need(data["marks"], data["error"] or "missing_whisper")
        marks = data["marks"]
    need(marks and len(marks) == len(p.align.pattern.findall(text)), "word_count")
    need(marks[-1][1] <= len(x) / s + 0.05, "duration")
    y, ts = p.process(x, [0] + [m[0] for m in marks[1:]])
    return x, y, marks, [round(t * s) for t in ts], p.digest(y.tobytes())


def process(args):
    data, held, retained = args
    batch, page, manifest, row, _, pos = data
    raw = (ir.LIVE / batch / (p.catalog.key(*page) + ".json")).read_bytes()
    need(p.digest(raw) == manifest, "baseline changed")
    old = json.loads(raw)["rows"][pos]
    items = row["words"] + row["sentences"] + [row["paragraph"]]
    src = dict(zip(held, sources(row, held), strict=True))
    sentences = len(items) - 1
    keep = {}
    for i in range(len(row["words"]), sentences):
        clip = retained[i]["clip"] if i in retained else old[i].get("clips", [None])[0]
        if not clip or not clip["bounds"]:
            continue
        for ref, v, t in src.values():
            if ref[2] == clip["master"]:
                keep[i] = dict(clip, clock=timeline(ref, v, t, M)[-1])
                break
    results = {}
    for i, why in held.items():
        need("hold" in old[i] and i not in retained, "baseline overlap")
        ref, v, t = src[i]
        results[i] = {
            "id": [a.key(data), i],
            "page": page,
            "par": row["location"][3],
            "mode": "paragraph" if i == sentences else "sentence",
            "tokens": items[i]["tokens"],
            "sha": ref[2],
            "reason": why,
            "attempts": {},
        }
    rescue(row, items, src, keep, results, timeline, OUT)
    return list(results.values())


def run():
    os.umask(0o077)
    rows = inputs()
    with (
        ProcessPoolExecutor(4, initializer=init) as pool,
        (OUT / "trial.tmp").open("w") as f,
    ):
        for i, group in enumerate(pool.map(process, rows, chunksize=6)):
            for r in group:
                print(json.dumps(r, ensure_ascii=False), file=f)
            if i % 100 == 0:
                print(i, len(rows), flush=True)
    (OUT / "trial.tmp").replace(OUT / "trial.jsonl")


if __name__ == "__main__":
    run()
