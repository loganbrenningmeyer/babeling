"""A.5.4 read-only queue reconciliation and advisory whole-take inventory."""

import json
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from itertools import pairwise

from acoustic_edges import locate
from acoustic_first import BASE as PLAN
from acoustic_first import PIN
from acoustic_report import check, keyed
from overlay_first import sentence_snapshot
from pause_first import extend
from realign_first import BASE, MODEL, OUT
from repair_first import RUN, default, digest, require
from sentence_queue import identity, readonly


def encode(r):
    return json.dumps(r, ensure_ascii=False, separators=(",", ":"))


def resolve(row, job, old, new):
    second = check(job, new, new["processed"], {**row, "receipt_hold": False})
    if row.get("reason") == "asr_review":
        return {"action": "hold", "reason": "asr_review"}
    if second["action"] == "consider_take":
        if row["action"] == "consider_take":
            a, b = locate(job["text"], row["text"])

            def failures(p):
                return {
                    k
                    for k in [str(a), str(b)]
                    if p["edges"].get(k, {}).get("hold")
                    in ("short_pause", "no_clear_pause")
                }

            same = failures(old) & failures(new["processed"])
            if same:
                return {**second, "failed_edges": sorted(same)}
        return {"action": "hold", "reason": "pause_disagreement"}
    if second["action"] == "listen":
        for k in map(str, second["word_span"]):
            if k not in old["edges"]:
                continue
            first = old["edges"][k].get("sample")
            other = new["processed"]["edges"][k]["sample"]
            if first is None or abs(first - other) > 1920:
                return {"action": "hold", "reason": "cut_disagreement"}
    return second


def refresh(jobs):
    with closing(readonly(default)) as db:
        db.execute("begin")
        stamp = datetime.now(UTC).isoformat()
        require(
            db.execute("select value from meta where key='signature'").fetchone()
            == (RUN,),
            "Run drift",
        )
        updated = {}
        for j, u, v, state, h, a, t, l in db.execute(
            "select j.id,j.unit,j.voice,j.state,j.sha,j.attempt,u.text,u.lang from jobs j join units u on j.unit=u.id where u.kind='passage'"
        ):
            if j not in jobs:
                continue
            r = jobs[j]
            require(
                (u, v, t, l) == (r["unit"], r["voice"], r["text"], r["lang"]),
                "Source drift",
            )
            updated[j] = (state, h, a)
    require(updated.keys() == jobs.keys(), "Incomplete source")
    return stamp, updated


def main(base=BASE, out=OUT, approvals=None):
    snap = json.loads((out / "snapshot.json").read_text())
    require(
        snap["source"] == digest((base / "summary.json").read_bytes())
        and snap["model"] == digest(MODEL.read_bytes()),
        "Drift",
    )
    require(digest((PLAN / "manifest.json").read_bytes()) == PIN, "Overlay drift")
    for path, meta in [(PLAN, "manifest.json"), (base, "summary.json")]:
        for name, h in json.loads((path / meta).read_text())["hashes"].items():
            require(digest((path / name).read_bytes()) == h, "Input drift")
    jobs = keyed(base / "jobs.jsonl")
    old = keyed(base / "processed.jsonl")
    new = keyed(out / "alignment.jsonl")
    rows = list(map(json.loads, (base / "decisions.jsonl").open()))
    require(
        set(new) == {r["job"] for r in rows if r["action"] in ("hold", "consider_take")}
        and len(new) == snap["jobs"],
        "Missing second alignment",
    )
    evidence = extend(jobs, old, new, base)
    (out / "extended.jsonl").write_text("".join(encode(e) + "\n" for e in evidence))
    stamp, live = refresh(jobs)
    qstamp, queue = sentence_snapshot(default.parent / "audio-sentence-24")
    blocked = set()
    for p in map(json.loads, (PLAN / "overlay.jsonl").open()):
        for g in p["groups"]:
            if g["action"] in ("whole_take", "receipt_hold"):
                blocked.add(
                    (tuple(p["location"]), tuple(g.get("atomic_tokens", g["tokens"])))
                )
    blocks = defaultdict(list)
    transitions = Counter()
    reasons = Counter()
    for r in rows:
        j = r["job"]
        state, h, a = live[j]
        r["previous"] = r["action"]
        r["prior_reason"] = r.get("reason")
        r["prior_ready"] = r.pop("block_ready_for_listening")
        r["timeline"] = "base"
        if r["action"] == "wait":
            r["reason"] = "new_audio" if state == "accepted" else state
            r["timeline"] = None
            r["latest_master"] = h
        elif (state, h, a) != ("accepted", r["master"], jobs[j]["attempt"]):
            r.update(action="hold", reason="source_changed")
        elif (
            approvals
            and (key := (j, tuple(r["location"]), tuple(r["tokens"]))) in approvals
        ):
            approved = approvals[key]
            require(
                r["master"] == approved["master"]
                and r["text"] == approved["text"]
                and r["source_sha"] == approved["source_sha"]
                and r.get("reason") == "asr_review",
                "Review drift",
            )
            r.pop("reason")
            r.update(
                action="listen",
                timeline="base",
                human_review="split_approved",
                **{k: approved[k] for k in ("range", "word_span", "word_starts")},
            )
            if approved.get("postprocess"):
                r["postprocess"] = approved["postprocess"]
        elif j in new:
            require(new[j]["master"] == r["master"], "Master drift")
            d = resolve(r, jobs[j], old[j], new[j])
            for k in ("reason", "range", "word_starts", "word_span"):
                r.pop(k, None)
            r.update(d, timeline="small")
        if r["action"] != "listen":
            for k in ("range", "word_starts", "word_span"):
                r.pop(k, None)
        block = tuple(r["location"]), tuple(r["atomic_tokens"] or r["tokens"])
        blocks[block, r["voice"]].append(r)
        transitions[r["previous"] + "/" + r["action"]] += 1
        if r.get("reason"):
            reasons[r["reason"]] += 1
    for (b, _), group in blocks.items():
        group.sort(key=lambda r: r["tokens"])
        ready = b not in blocked and all(r["action"] == "listen" for r in group)
        if ready:
            for x, y in pairwise(group):
                if (
                    x["job"] == y["job"]
                    and x["source"] == y["source"] == "isolation"
                    and x["range"][1] != y["range"][0]
                ):
                    ready = False
        for r in group:
            r["block_ready_for_listening"] = ready
    inventory = {}
    for t in map(json.loads, (PLAN / "inventory.jsonl").open()):
        key = t["id"]
        require(
            key == identity(t["lang"], t["voice"], t["text"]) and key not in inventory,
            "Duplicate",
        )
        t["origin"] = t.pop("status")
        t.pop("master")
        t.pop("sentence_job")
        inventory[key] = t
    alternatives = defaultdict(list)
    for r in rows:
        l = r["location"][2]
        key = identity(l, r["voice"], r["text"])
        if r["block_ready_for_listening"]:
            alternatives[key].append(
                {k: r[k] for k in ("job", "master", "range", "location", "timeline")}
            )
        if r["action"] != "consider_take":
            continue
        task = inventory.setdefault(
            key,
            {
                "id": key,
                "voice": r["voice"],
                "lang": l,
                "text": r["text"],
                "origin": "paired_pause_failure",
                "allow_split": False,
                "retry": "whole_only",
                "publish": False,
                "occurrences": [],
            },
        )
        task.setdefault("failures", []).append(
            {
                k: r[k]
                for k in (
                    "job",
                    "location",
                    "tokens",
                    "master",
                    "failed_edges",
                    "source_sha",
                )
            }
        )
    require(set(queue) <= inventory.keys(), "Unknown current sentence")
    with (out / "requirements.jsonl").open("w") as f:
        for k, t in sorted(inventory.items()):
            q = queue.get(k)
            if q:

                def use(x):
                    return x["location"], x["tokens"], x["source_sha"], x["units"]

                require(
                    all(
                        use(x) in list(map(use, t["occurrences"]))
                        for x in q["occurrences"]
                    ),
                    "Queue scope drift",
                )
                t.update(
                    status="queue_" + q["state"],
                    sentence_job=q["job"],
                    master=q["master"],
                )
            elif k in alternatives:
                t.update(status="check_reuse", alternatives=alternatives[k])
            elif t["origin"] == "paired_pause_failure":
                t["status"] = "review_whole_take"
            elif t["origin"] in ("prior_unqueued", "new_review"):
                t["status"] = t["origin"]
            else:
                raise ValueError("Queue membership changed")
            t["enqueue"] = False
            print(encode(t), file=f)
    with (out / "decisions.jsonl").open("w") as f:
        for r in rows:
            print(encode(r), file=f)
    summary = {
        "source": stamp,
        "sentence": qstamp,
        "jobs": len(new),
        "transitions": transitions,
        "reasons": reasons,
        "before_ready": sum(r["prior_ready"] for r in rows),
        "ready": sum(r["block_ready_for_listening"] for r in rows),
        "requirements": Counter(t["status"] for t in inventory.values()),
        "new_audio_jobs": sum(
            jobs[j]["state"] != "accepted" and st == "accepted"
            for j, (st, _, _) in live.items()
        ),
        "enqueued": 0,
        "hashes": {p.name: digest(p.read_bytes()) for p in out.glob("*.jsonl")},
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
