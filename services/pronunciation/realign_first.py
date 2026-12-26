"""Offline A.5.4. Recheck every held or fallback take with Whisper small."""

import json
from multiprocessing import get_context

from acoustic_edges import locate, measure
from acoustic_first import (
    align,
    default,
    digest,
    records,
    require,
    storage,
    times,
    waveform,
)

BASE = default / "phase-a5-3"
OUT = default / "phase-a5-4"
MODEL = align.MODEL.with_name("small.pt")


def init(store):
    global STORE, MODEL_INSTANCE
    import torch
    import whisper

    torch.set_num_threads(2)
    STORE = store
    MODEL_INSTANCE = whisper.load_model(str(MODEL), device="cpu")


def realign(pair):
    r, edges = pair
    x = waveform(STORE, r)
    marks = times(x, r["lang"], r["text"], MODEL_INSTANCE)
    return {
        "job": r["job"],
        "master": r["master"],
        "marks": marks,
        "processed": measure(x, marks, edges),
    }


def scan(base=BASE, out=OUT):
    summary = json.loads((base / "summary.json").read_text())
    for name, h in summary["hashes"].items():
        require(digest((base / name).read_bytes()) == h, "Input drift")
    jobs = {r["job"]: r for r in records(base / "jobs.jsonl")}
    decisions = list(records(base / "decisions.jsonl"))
    edges = {
        r["job"]: set() for r in decisions if r["action"] in ("hold", "consider_take")
    }
    for r in decisions:
        j = r["job"]
        if j in edges:
            require(jobs[j]["master"] == r["master"], "Master drift")
            edges[j].update(locate(jobs[j]["text"], r["text"]) or ())
    out.mkdir(exist_ok=True)
    pin = {
        "model": digest(MODEL.read_bytes()),
        "source": digest((base / "summary.json").read_bytes()),
        "jobs": len(edges),
    }
    snapshot = out / "snapshot.json"
    if snapshot.exists():
        require(json.loads(snapshot.read_text()) == pin, "Snapshot drift")
    else:
        snapshot.write_text(json.dumps(pin))
    dest = out / "alignment.jsonl"
    done = {r["job"] for r in records(dest)} if dest.exists() else set()
    todo = [(jobs[j], edges[j]) for j in edges if j not in done]
    print(len(todo))
    with (
        get_context("spawn").Pool(4, initializer=init, initargs=(storage(),)) as pool,
        dest.open("a") as f,
    ):
        for i, r in enumerate(pool.imap_unordered(realign, todo)):
            print(json.dumps(r), file=f, flush=True)
            if i % 100 == 0:
                print(i)


if __name__ == "__main__":
    scan()
