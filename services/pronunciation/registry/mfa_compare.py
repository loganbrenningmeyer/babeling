"""Shadow B.4 replay. No production registry, receipt or checkpoint writes."""

import json
import sqlite3
import sys

from functools import lru_cache
from multiprocessing import get_context

import process_selection as worker
import quality
from mfa_snapshot import OUT, WORD, require


from mfa_words import group

@lru_cache(8)
def timeline(ref, lang, text, model):
    h = ref[2]
    v, _ = jobs[h]
    require(h in alignments, "missing_mfa")
    marks = group(text, alignments[h])
    x, sr = worker.sf.read(OUT / "input" / v[:4] / v / (h + ".flac"))
    require(sr == 24000 and len(marks) > 0, "audio")
    y, starts = worker.process(x, [0] + [m[0] for m in marks[1:]])
    return x, y, [round(t * sr) for t in starts], marks, None


def init():
    global jobs, alignments
    jobs = json.loads((OUT / "jobs.json").read_bytes())
    alignments = dict(map(json.loads, (OUT / "mfa.jsonl").open()))
    worker.timeline = timeline
    worker.OUT = quality.ROOT = OUT
    worker.db = sqlite3.connect(":memory:")
    worker.db.execute("create table clip(id text primary key,body text)")
    worker.recipe = "mfa345"
    worker.compatible = None
    worker.texts = {}


def replay(pair):
    r, d = pair
    entries = r["sentences"] + [r["paragraph"]]
    results = []
    original = []
    for item in entries:
        state = item["state"]
        original.append(state)
        ref = item.get("take") or item.get("parent")
        if ref:
            worker.texts[tuple(ref)] = jobs[ref[2]][1]
        if state in ("listen", "neighbor_review", "process_cut"):
            for k in ["processed_range", "word_starts", "timeline"]:
                item.pop(k, None)
            item["state"] = "needs_isolation"
        try:
            if "sequence" in item:
                seq = [results[i] for i in item["sequence"]]
                require(all(q.get("clips") for q in seq), "sequence_incomplete")
                result = {"clips": [q["clips"][0] for q in seq]}
            elif item["state"] in ("process", "needs_isolation"):
                result = {"clips": [worker.clip_for(r, item, False)]}
            else:
                result = {"hold": state}
        except ValueError as e:
            result = {"hold": str(e)}
        results.append(result)
    new = quality.classify({**r, "words": []}, results)
    return [
        r["location"],
        r["voice"],
        original,
        d["sentence"] + d["paragraph"],
        new["sentence"] + new["paragraph"],
        results,
    ]


if __name__ == "__main__":
    pairs = json.loads((OUT / "baseline.json").read_bytes())
    section = sys.argv[1]
    pairs = [p for p in pairs if (p[0]["location"][2] == "de") == (section == "de")]
    with (
        get_context("spawn").Pool(6, initializer=init) as pool,
        (OUT / (section + ".jsonl")).open("w") as f,
    ):
        for i, result in enumerate(pool.imap(replay, pairs, chunksize=3)):
            print(json.dumps(result), file=f, flush=True)
            if i % 100 == 0:
                print(i)
