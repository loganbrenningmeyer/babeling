"""Read-only Italian shadow replay. Never writes renderer or audit checkpoints."""

import json
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from unittest.mock import patch

import numpy as np

import offline_alignment as oa
import whisper_replay as w
from whisper_hold_trial import OUT, a, inputs, ir, p, sources

ROOT = OUT / "acoustic_trial"
POLICIES = (
    "control",
    "speech38",
    "speech15",
    "pause60",
    "filter",
    "pin",
    "joint",
    "joint38",
)


def init():
    global baseline
    w.model = p.digest(p.align.MODEL.read_bytes())
    ir.init(ROOT)
    baseline = {
        tuple(r["id"]): r for r in map(json.loads, (OUT / "trial.jsonl").open())
    }


@lru_cache(8)
def starts(ref, v, t, m):
    x, _, marks, _, _ = w.timeline(ref, v, t, m)
    return p.process(x, [0] + [q[0] for q in marks[1:]])[1]


def gaps(e, pts, k, samples, policy):
    prev, mark = pts[k - 1 : k + 1]
    nxt = pts[k + 1] if k + 1 < len(pts) else samples / p.RATE
    lo = int(np.ceil(max(mark - 0.32, prev + 0.045) * 200))
    hi = int(np.floor(min(mark + 0.14, nxt - 0.045) * 200))
    raw = (
        [
            (int(u + lo), int(v + lo))
            for u, v in p.level.runs(e[lo:hi] < 10**-4.5)
            if v - u >= 10
        ]
        if hi > lo
        else []
    )
    if len(raw) > 1 and policy not in ("filter", "joint", "joint38"):
        return []
    valid = []
    for u, v in raw:
        if v - u < (12 if policy == "pause60" else 16):
            continue
        left = e[max(round(prev * 200), u - 100) : u]
        right = e[v : min(round(nxt * 200), v + 100)]
        threshold = 10 ** (-3.8 if policy in ("speech38", "joint38") else -3.5)
        count = 3 if policy == "speech15" else 5
        if min(np.count_nonzero(x > threshold) for x in (left, right)) >= count:
            valid.append((120 * u, 120 * v))
    return valid


def choose(ours, other, pin, policy):
    # Preserve the existing sample only with full quiet padding on either side.
    if pin is not None and policy in ("pin", "joint", "joint38"):
        if any(u + 960 <= pin <= v - 960 for u, v in ours):
            return pin
        return None
    if policy in ("joint", "joint38"):
        ours = [
            (max(u, x), min(v, y))
            for u, v in ours
            for x, y in other
            if min(v, y) - max(u, x) >= 1920
        ]
    if len(ours) == 1:
        u, v = ours[0]
        return (u + v) // 2


def replay(args):
    data, held, retained = args
    batch, page, manifest, row, _, pos = data
    key = a.key(data)
    pending = {i: baseline[key, i] for i in held if "clip" not in baseline[key, i]}
    if not pending:
        return []
    raw = (ir.LIVE / batch / (p.catalog.key(*page) + ".json")).read_bytes()
    p.require(p.digest(raw) == manifest, "manifest drift")
    old = json.loads(raw)["rows"][pos]
    items = row["words"] + row["sentences"] + [row["paragraph"]]
    src = dict(zip(pending, sources(row, pending), strict=True))
    keep = {}
    for i in range(len(row["words"]), len(items) - 1):
        c = (
            baseline[key, i].get("clip")
            if i in held
            else retained[i]["clip"]
            if i in retained
            else old[i].get("clips", [None])[0]
        )
        if c and c["bounds"]:
            for ref, v, t in src.values():
                if ref[2] == c["master"]:
                    keep[i] = dict(
                        c, clock=c.get("clock") or w.timeline(ref, v, t, oa.M)[-1]
                    )
                    break
    records = []
    choices = {name: {} for name in POLICIES}
    for i, r in pending.items():
        rec = {
            "id": r["id"],
            "reason": r["reason"],
            "sha": r["sha"],
            "first": r["attempts"].get("1-whisper-base"),
            "results": {},
        }
        records.append(rec)
        ref, v, t = src[i]
        span = p.locate(t, items[i]["text"]) if items[i]["state"] != "process" else None
        if (
            not span
            or items[i]["state"] == "process"
            or r["reason"]
            in ("token_mismatch", "no_speech_phones", "missing_alignment")
        ):
            continue
        timelines = {}
        for m in (oa.M, oa.W):
            try:
                timelines[m] = w.timeline(ref, v, t, m)
            except ValueError as exc:
                if str(exc) in ("master drift", "wrong master", "rate drift"):
                    raise
        if len(timelines) != 2 or timelines[oa.M][-1] != timelines[oa.W][-1]:
            continue
        y = timelines[oa.M][1]
        e = np.mean(y[: len(y) // 120 * 120].reshape(-1, 120) ** 2, axis=1)
        if not np.isfinite(y).all() or not np.any(e > 10**-3.5):
            continue
        rec["paired"] = True
        cache = {}
        for name in POLICIES:
            for m, n in [(oa.M, oa.W), (oa.W, oa.M)]:
                pts = timelines[m][3]
                edges = {}
                for k, j, side in [(span[0], i - 1, 1), (span[1], i + 1, 0)]:
                    if k in (0, len(pts)):
                        continue
                    peer = keep.get(j)
                    pin = (
                        peer["bounds"][side]
                        if peer and peer["master"] == ref[2]
                        else None
                    )
                    u = gaps(e, starts(ref, v, t, m), k, len(y), name)
                    z = gaps(e, starts(ref, v, t, n), k, len(y), name)
                    cut = choose(u, z, pin, name)
                    if cut is None:
                        break
                    edges[str(k)] = {
                        "sample": cut,
                        "quiet_ms": max(2 * min(cut - b, d - cut) / 24 for b, d in u),
                    }
                else:
                    tag = (m, tuple(x["sample"] for x in edges.values()))
                    if tag not in cache:
                        ev = {"samples": len(y), "points": pts, "edges": edges}
                        with patch.object(p, "measure", lambda *_, ev=ev: ev):
                            try:
                                c = oa.render(
                                    row, items[i], ref, t, m, True, w.timeline, ROOT
                                )
                                if not any(
                                    oa.conflict(i, c, j, q) for j, q in keep.items()
                                ):
                                    cache[tag] = c
                                else:
                                    cache[tag] = None
                            except ValueError as exc:
                                if "drift" in str(exc):
                                    raise
                                cache[tag] = None
                    if cache[tag]:
                        choices[name][i] = cache[tag]
                        break
    for rec in records:
        i = rec["id"][1]
        for name, cs in choices.items():
            if i in cs and not any(
                oa.conflict(i, cs[i], j, c) for j, c in cs.items() if j != i
            ):
                rec["results"][name] = cs[i]
    return records


if __name__ == "__main__":
    os.umask(0o077)
    ROOT.mkdir(exist_ok=True)
    with (
        ProcessPoolExecutor(4, initializer=init) as pool,
        (ROOT / "results.tmp").open("w") as f,
    ):
        for records in pool.map(replay, inputs(), chunksize=3):
            for rec in records:
                print(json.dumps(rec), file=f)
    (ROOT / "results.tmp").replace(ROOT / "results.jsonl")
