"""Private A.5.5 planning views, never imports or submits jobs."""

import csv
import io
import itertools
import json
from collections import Counter
from contextlib import closing
from pathlib import Path

import numpy as np
import soundfile as sf

from acoustic_first import default, digest, records, require
from finish_first import OUT
from overlay_first import sentence_snapshot
from refresh_first import ROOT
from sentence_queue import identity, readonly

SENT = default.parent / "audio-sentence-24"
PLAN = default / "phase-a5-2"


def audit_masters():
    stamp, queue = sentence_snapshot(SENT)
    with closing(readonly(SENT)) as db:
        store = Path(
            db.execute("select value from meta where key='store'").fetchone()[0]
        )
        rows = list(
            db.execute(
                "select j.id,j.sha,j.bytes,j.seconds,j.voice,u.text,s.candidate,u.lang from jobs j join units u on u.id=j.unit join sentences s on s.job=j.id"
            )
        )
        end, upper = db.execute(
            "select max(stop),sum(rate*(stop-start)/3600) from charges"
        ).fetchone()
    billing = json.loads((SENT / "billing.json").read_text())
    require(billing["asof"] >= end, "Incomplete billing")
    require(len(rows) == len(queue), "Job count")
    with (ROOT / "completed.jsonl").open("w") as out:
        for j, h, size, s, v, t, k, l in rows:
            require(
                queue[k]["state"] == "accepted"
                and queue[k]["master"] == h
                and k == identity(l, v, t),
                "Receipt",
            )
            data = (store / h[:2] / h[2:4] / (h + ".flac")).read_bytes()
            require(digest(data) == h and len(data) == size, "Bytes")
            x, rate = sf.read(io.BytesIO(data))
            require(
                rate == 24000
                and x.ndim == 1
                and abs(s - len(x) / rate) < 0.01
                and np.isfinite(x).all()
                and np.max(abs(x)) > 0.001,
                "Audio",
            )
            print(
                json.dumps(
                    {
                        "id": k,
                        "job": j,
                        "master": h,
                        "seconds": s,
                        "voice": v,
                        "characters": len(t),
                    }
                ),
                file=out,
            )
    (ROOT / "benchmark.json").write_text(
        json.dumps(
            {
                "stamp": stamp,
                "estimated": billing["cost"],
                "allocated": upper,
                "seconds": sum(r[3] for r in rows),
                "bytes": sum(r[2] for r in rows),
                "jobs": len(rows),
            },
            indent=2,
        )
    )


def plan():
    benchmark = json.loads((ROOT / "benchmark.json").read_text())
    done = keyed_by_id(ROOT / "completed.jsonl")
    tasks = keyed_by_id(OUT / "requirements.jsonl")
    require(
        set(done) == {k for k, r in tasks.items() if r["status"] == "queue_accepted"},
        "Queue drift",
    )
    sec = Counter()
    chars = Counter()
    for k, r in done.items():
        require(r["master"] == tasks[k]["master"], "Master drift")
        sec[r["voice"]] += r["seconds"]
        chars[r["voice"]] += r["characters"]
    ready = set()
    for r in records(OUT / "decisions.jsonl"):
        if r["block_ready_for_listening"]:
            ready.add(identity(r["location"][2], r["voice"], r["text"]))
    groups = {}
    for p in records(PLAN / "overlay.jsonl"):
        for g in p["groups"]:
            groups[tuple(p["location"]), tuple(g["tokens"])] = g
    lanes = Counter()
    hours = Counter()
    with (ROOT / "plan.jsonl").open("w") as f, (ROOT / "review.csv").open("w") as c:
        w = csv.writer(c)
        w.writerow(
            [
                "priority",
                "reason",
                "book",
                "page",
                "language",
                "voice",
                "prompt",
                "id",
                "estimated_seconds",
            ]
        )
        for k, t in tasks.items():
            if k in done:
                continue
            require(
                not t["enqueue"] and not t["publish"] and not t["allow_split"],
                "Unsafe task",
            )
            uses = t["occurrences"] or t["failures"]
            gs = [groups[tuple(x["location"]), tuple(x["tokens"])] for x in uses]
            if k in ready or t["status"] == "check_reuse":
                lane = "check_reuse"
            elif t["status"] == "review_whole_take":
                lane = "pause_review"
            elif any(g["edited"] for g in gs):
                lane = "spoken_edit"
            elif t.get("prior") == "beyond_pilot" or len(t["text"]) > 737:
                lane = "long_form"
            elif t.get("prior") == "boundary_check":
                lane = "boundary_check"
            elif t.get("prior") == "first_batch":
                lane = "earlier_hold"
            elif all(len(g["units"]) == 1 for g in gs):
                lane = "prompt_difference"
            elif any(g["changed"] for g in gs):
                lane = "revised_boundary"
            elif any(g["shared"] or "atomic_tokens" in g for g in gs):
                lane = "shared_block"
            else:
                lane = "standalone_split"
            priority = {
                "spoken_edit": 1,
                "revised_boundary": 2,
                "standalone_split": 2,
                "shared_block": 2,
                "pause_review": 3,
                "check_reuse": 0,
            }.get(lane, 4)
            v = t["voice"]
            duration = round(len(t["text"]) * sec[v] / chars[v], 3)
            lanes[lane] += 1
            hours[lane] += duration / 3600
            t.update(lane=lane, priority=priority, estimated_seconds=duration)
            print(json.dumps(t, ensure_ascii=False), file=f)
            w.writerow(
                [
                    priority,
                    lane,
                    *uses[0]["location"][:2],
                    t["lang"],
                    v,
                    t["text"],
                    k,
                    duration,
                ]
            )
        for r in records(ROOT / "source-repairs.jsonl"):
            for v, k in r["ids"].items():
                require(
                    k not in tasks and k not in ready and r["match_unit"] is None,
                    "Source overlap",
                )
                t = {
                    "id": k,
                    "lang": r["lang"],
                    "voice": v,
                    "text": r["text"],
                    "occurrences": r["parts"],
                    "lane": r["reason"],
                    "priority": 1,
                    "allow_split": False,
                    "publish": False,
                    "enqueue": False,
                    "status": "source_review",
                    "retry": "whole_only",
                    "verify_neighbors": True,
                }
                duration = round(len(t["text"]) * sec[v] / chars[v], 3)
                t["estimated_seconds"] = duration
                tasks[k] = t
                lanes[t["lane"]] += 1
                hours[t["lane"]] += duration / 3600
                print(json.dumps(t, ensure_ascii=False), file=f)
                w.writerow(
                    [
                        1,
                        t["lane"],
                        *r["parts"][0]["location"][:2],
                        t["lang"],
                        v,
                        t["text"],
                        k,
                        duration,
                    ]
                )
    require(len(done) + sum(lanes.values()) == len(tasks), "Lost task")
    rates = {
        name: benchmark[name] * 3600 / benchmark["seconds"]
        for name in ("estimated", "allocated")
    }
    costs = {
        lane: {key: h * rate for key, rate in rates.items()}
        for lane, h in hours.items()
    }
    stats = {
        "lanes": lanes,
        "hours": hours,
        "cost_usd": costs,
        "benchmark": benchmark,
        "enqueued": 0,
    }
    (ROOT / "plan.json").write_text(json.dumps(stats, indent=2))
    print(lanes, hours)


def keyed_by_id(path):
    data = {}
    for r in records(path):
        require(r["id"] not in data, "Duplicate")
        data[r["id"]] = r
    return data


def verify():
    previous = default / "phase-a5-4"

    def slot(r):
        return tuple(r["location"]), tuple(r["tokens"]), r["job"], r["source_sha"]

    before = {slot(r): r for r in records(previous / "decisions.jsonl")}
    human = {
        slot(r): r
        for r in records(default / "phase-a5-3/decisions.jsonl")
        if r.get("reason") == "asr_review"
    }
    checked = Counter()
    side = {}
    for r in records(OUT / "decisions.jsonl"):
        a = before.pop(slot(r))
        require(not r["publish"], "Published")
        if r.get("human_review"):
            origin = human.pop(slot(r))
            require(
                all(
                    origin[k] == r[k]
                    for k in ("range", "word_starts", "master", "text")
                ),
                "Changed approved recording",
            )
            checked["approved_clips"] += 1
            checked["breath"] += bool(r.get("postprocess"))
        if r["action"] == "listen":
            lo, hi = r["range"]
            cues = r["word_starts"] + [hi - lo]
            require(
                cues[0] == 0 and all(u < v for u, v in itertools.pairwise(cues)),
                "Timing",
            )
        if a["block_ready_for_listening"]:
            checked["lost_ready"] += not r["block_ready_for_listening"]
        if r["block_ready_for_listening"] and not a["block_ready_for_listening"]:
            checked["new_ready"] += 1
        if r["atomic_tokens"]:
            key = (tuple(r["location"]), tuple(r["atomic_tokens"]), r["voice"])
            side.setdefault(key, []).append(
                {k: r[k] for k in ("tokens", "job", "action", "master", "timeline")}
            )
    require(not before and not human and checked["breath"] == 1, "Coverage")
    with (ROOT / "blocks.jsonl").open("w") as f:
        blocks = {}
        for t in records(ROOT / "plan.jsonl"):
            for x in t["occurrences"]:
                if x.get("atomic_tokens"):
                    key = tuple(x["location"]), tuple(x["atomic_tokens"]), t["voice"]
                    blocks.setdefault(key, []).append(t["id"])
        for key, ids in blocks.items():
            loc, span, voice = key
            others = side.get(key, [])
            reason = (
                "hold"
                if any(x["action"] != "listen" for x in others)
                else "check_together"
            )
            checked[reason] += 1
            print(
                json.dumps(
                    {
                        "location": loc,
                        "tokens": span,
                        "voice": voice,
                        "requirements": ids,
                        "neighbors": others,
                        "action": reason,
                        "publish": False,
                    }
                ),
                file=f,
            )
    done = keyed_by_id(ROOT / "completed.jsonl")
    tasks = keyed_by_id(ROOT / "plan.jsonl")
    require(
        not set(done) & tasks.keys()
        and all(
            not t["enqueue"]
            and not t["allow_split"]
            and k == identity(t["lang"], t["voice"], t["text"])
            for k, t in tasks.items()
        ),
        "Task coverage",
    )
    require(
        set(keyed_by_id(OUT / "requirements.jsonl")) <= done.keys() | tasks.keys(),
        "Lost requirement",
    )
    (ROOT / "verification.json").write_text(json.dumps(checked, indent=2))
    print(checked)


if __name__ == "__main__":
    plan()
    verify()
