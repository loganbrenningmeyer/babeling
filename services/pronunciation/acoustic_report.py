"""Reconcile acoustic evidence without creating runnable synthesis requests."""

import argparse
import json
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

from acoustic_edges import locate
from acoustic_first import BASE, PIN, RATE, align, default, digest, records, require
from overlay_first import sentence_snapshot
from sentence_queue import identity


def check(job, m, p, use):
    if job["state"] != "accepted":
        return {"action": "wait", "reason": job["state"]}

    def hold(reason):
        return {"action": "hold", "reason": reason}

    if job["attempt"] >= 2 or use["receipt_hold"]:
        return hold("receipt")
    if "hold" in p:
        return hold(p["hold"])
    if use["unit"] != job["unit"] or use["location"][2] != job["lang"]:
        return hold("mapping")
    span = locate(job["text"], use["text"])
    if not span:
        return hold("ambiguous_text")
    i, j = span
    points = p["points"]
    marks = m["marks"]
    n = len(points)
    if j > n or n != len(marks) or n != len(align.pattern.findall(job["text"])):
        return hold("word_count")
    if any(b - a < 0.04 - 1e-6 for a, b, _ in marks[max(i - 1, 0) : j + 1]):
        return hold("compressed_alignment")
    if min(marks[k][2] for k in {i, j - 1, max(0, i - 1), min(j, n - 1)}) < 0.01:
        return hold("uncertain_edge")
    edges = [p["edges"][str(k)] for k in (i, j) if 0 < k < n]
    issues = [e["hold"] for e in edges if "hold" in e]
    if issues:
        if all(v in ("no_clear_pause", "short_pause") for v in issues):
            return {"action": "consider_take", "reason": issues[0]}
        return hold(
            next(v for v in issues if v not in ("no_clear_pause", "short_pause"))
        )
    a = p["edges"][str(i)]["sample"] if i else 0
    b = p["edges"][str(j)]["sample"] if j < n else p["samples"]
    cues = [0] + [v - a for v in points[i + 1 : j]]
    if (
        b - a < 0.08 * RATE
        or any(y - x < 0.04 * RATE for x, y in pairwise(cues + [b - a]))
        or (i and a <= points[i - 1])
        or b <= points[j - 1]
    ):
        return hold("highlight_timing")
    return {
        "action": "listen",
        "range": [a, b],
        "word_starts": cues,
        "word_span": [i, j],
    }


def keyed(path):
    data = {}
    for r in records(path):
        require(r["job"] not in data, "Duplicate results")
        data[r["job"]] = r
    return data


def report(out):
    snap = json.loads((out / "snapshot.json").read_text())
    require(
        snap["source"] == PIN == digest((BASE / "manifest.json").read_bytes())
        and snap["model"] == digest(align.MODEL.read_bytes()),
        "Snapshot drift",
    )
    pins = json.loads((BASE / "manifest.json").read_text())["hashes"]
    for name in ["isolation", "exact", "inventory", "overlay"]:
        require(
            digest((BASE / (name + ".jsonl")).read_bytes()) == pins[name + ".jsonl"],
            "Source drift",
        )
    jobs = keyed(out / "jobs.jsonl")
    marks = keyed(out / "marks.jsonl")
    processed = keyed(out / "processed.jsonl")
    require(
        {j for j, r in jobs.items() if r["state"] == "accepted"}
        == marks.keys()
        == processed.keys(),
        "Incomplete scan",
    )
    require(
        all(jobs[j]["master"] == m["master"] for j, m in marks.items()), "Master drift"
    )
    sample = json.loads((out / "sample.json").read_text())
    disputed = set()
    for item in sample:
        require(jobs[item["job"]]["master"] == item["master"], "Sample drift")
        if not item["edge_match"] or not item["context_match"]:
            disputed.add(item["job"])
    stamp, queue = sentence_snapshot(default.parent / "audio-sentence-24")
    prior = {r["id"] for r in records(BASE / "inventory.jsonl")}
    counts = defaultdict(Counter)
    reasons = Counter()
    by_voice = defaultdict(Counter)
    blocks = defaultdict(list)
    unresolved = set()
    for p in records(BASE / "overlay.jsonl"):
        for g in p["groups"]:
            if g["action"] in ("whole_take", "receipt_hold"):
                unresolved.add(
                    (tuple(p["location"]), tuple(g.get("atomic_tokens", g["tokens"])))
                )
    results = []
    for name in ["isolation", "exact"]:
        for r in records(BASE / (name + ".jsonl")):
            for q in r["receipts"]:
                j = q["job"]
                job = jobs[j]
                require(
                    q["voice"] == job["voice"] and job["unit"] == r["unit"],
                    "Receipt mapping",
                )
                if name == "exact":
                    require(job["text"] == r["text"], "Prompt drift")
                decision = check(job, marks.get(j), processed.get(j), r)
                if j in disputed and decision["action"] == "listen":
                    decision.update(action="hold", reason="asr_review")
                row = {
                    k: r[k]
                    for k in (
                        "location",
                        "scope",
                        "source_sha",
                        "tokens",
                        "atomic_tokens",
                        "text",
                        "unit",
                    )
                }
                row.update(
                    job=j,
                    voice=q["voice"],
                    master=job["master"],
                    source=name,
                    publish=False,
                    **decision,
                )
                block = (tuple(r["location"]), tuple(r["atomic_tokens"] or r["tokens"]))
                blocks[block, q["voice"]].append(row)
                results.append(row)
                counts[name][row["action"]] += 1
                by_voice[row["voice"]][row["action"]] += 1
                if "reason" in row:
                    reasons[row["reason"]] += 1
    block_stats = Counter()
    for (block, voice), rows in blocks.items():
        ready = block not in unresolved and all(t["action"] == "listen" for t in rows)
        rows.sort(key=lambda t: t["tokens"])
        for a, b in pairwise(rows):
            if (
                ready
                and a["job"] == b["job"]
                and a["source"] == b["source"] == "isolation"
                and a["range"][1] != b["range"][0]
            ):
                ready = False
        for row in rows:
            row["block_ready_for_listening"] = ready
            if row["action"] == "listen":
                block_stats["ready" if ready else "neighbor_hold"] += 1
    reusable = {
        identity(r["location"][2], r["voice"], r["text"])
        for r in results
        if r["block_ready_for_listening"]
    }
    candidates = {}
    with (out / "decisions.jsonl").open("w") as f:
        for r in results:
            print(json.dumps(r, ensure_ascii=False), file=f)
            if r["action"] != "consider_take":
                continue
            key = identity(r["location"][2], r["voice"], r["text"])
            status = (
                "existing_queue"
                if key in queue
                else "existing_inventory"
                if key in prior
                else "check_other_use"
                if key in reusable
                else "review_only"
            )
            task = candidates.setdefault(
                key,
                {
                    "id": key,
                    "status": status,
                    "publish": False,
                    "allow_split": False,
                    "voice": r["voice"],
                    "lang": r["location"][2],
                    "text": r["text"],
                    "evidence": [],
                },
            )
            task["evidence"].append(
                {
                    k: r[k]
                    for k in ("location", "tokens", "master", "reason", "source_sha")
                }
            )
    with (out / "fallback-review.jsonl").open("w") as f:
        for key in sorted(candidates):
            print(json.dumps(candidates[key], ensure_ascii=False), file=f)
    report = {
        "snapshot": snap,
        "sample_pairs": len(sample),
        "sample_review": len(disputed),
        "sample_sha": digest((out / "sample.json").read_bytes()),
        "source_files": {
            p.name: digest(p.read_bytes())
            for p in [
                *Path(__file__).parent.glob("acoustic_*.py"),
                Path(align.__file__),
                Path(align.__file__).with_name("level.py"),
            ]
        },
        "sentence_snapshot": stamp,
        "jobs": Counter(r["state"] for r in jobs.values()),
        "aligned": sum("marks" in r for r in marks.values()),
        "verified_signals": sum("samples" in r for r in marks.values()),
        "checks": counts,
        "blocks_by_use": block_stats,
        "reasons": reasons,
        "voices": by_voice,
        "fallback": Counter(r["status"] for r in candidates.values()),
        "publish": False,
        "enqueued": 0,
    }
    report["hashes"] = {p.name: digest(p.read_bytes()) for p in out.glob("*.jsonl")}
    (out / "summary.json").write_text(json.dumps(report, indent=2))
    print(counts, block_stats, reasons, report["fallback"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("destination", type=Path)
    report(p.parse_args().destination)
