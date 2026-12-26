"""Phase A.3 private staging only. No controller or worker calls."""

import argparse
import json
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from reconcile_first import encode
from repair_first import PINS, RUN, default, digest, require


def lines(path):
    with path.open() as source:
        yield from source


def risks(g):
    t = g["text"]
    flags = []
    if "atomic_tokens" in g:
        flags.append("shared_block")
    if len(t) > 737:
        flags.append("beyond_pilot")
    end = t.rstrip('”’"»)]} ')
    if (
        not end.endswith((".", "!", "?", "…"))
        or re.search(r'[.!?…][”’"»)]*\s+\S', end)
        or not t.lstrip('—–-«“‘"¿¡( ')[:1].isupper()
    ):
        flags.append("boundary_check")
    return flags


def lane(flags):
    for flag in ("receipt_check", "boundary_check", "beyond_pilot", "shared_block"):
        if flag in flags:
            return flag
    return "first_batch"


def write(out, name, rows):
    with (out / (name + ".jsonl")).open("w") as f:
        for row in rows:
            print(encode(row), file=f)


def build(src, out):
    meta = json.loads((src / "manifest.json").read_text())
    require(meta["pins"] == PINS and meta["run"] == RUN, "Wrong inputs")
    for name in ["overlay.jsonl", "single_take.jsonl", "long_form_pilot.jsonl"]:
        require(digest((src / name).read_bytes()) == meta["hashes"][name], name)
    with closing(
        sqlite3.connect((default / "queue.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("begin")
        require(
            db.execute("select value from meta where key='signature'").fetchone()
            == (RUN,),
            "Wrong catalog",
        )
        stamp = datetime.now(UTC).isoformat()
        receipts = {
            (u, v): [j, s, a, h]
            for u, v, j, s, a, h in db.execute(
                "select unit,voice,id,state,attempt,sha from jobs where kind='passage'"
            )
        }
        stats = {
            v: (secs / chars, size / secs)
            for v, chars, secs, size in db.execute(
                """select voice,sum(length(text)),sum(seconds),sum(bytes) from jobs j join units u on j.unit=u.id where j.kind='passage' and state='accepted' and length(text)>=100 group by voice"""
            )
        }
        rates = db.execute("select min(rate),max(rate) from charges").fetchone()
    groups = {}
    holds = []
    blocks = {}
    for line in lines(src / "overlay.jsonl"):
        p = json.loads(line)
        for g in p["groups"]:
            if not g["split"]:
                continue
            loc = p["location"]
            k = tuple(loc + g["tokens"])
            if g["action"] == "review":
                holds.append(
                    {
                        "location": loc,
                        "group": g,
                        "source_sha": p["source_sha"],
                        "findings": p["findings"],
                    }
                )
                continue
            require(
                g["action"] in ("single_take", "long_form_pilot")
                and not g["reasons"]
                and not p["holds"]
                and k not in groups,
                "Unexpected group",
            )
            block = None
            if "atomic_tokens" in g:
                span = g["atomic_tokens"]
                block = digest(encode(loc + span).encode())
                members = [
                    m
                    for m in p["groups"]
                    if span[0] <= m["tokens"][0] and m["tokens"][1] <= span[1]
                ]
                blocks[block] = {
                    "id": block,
                    "location": loc,
                    "tokens": span,
                    "members": members,
                }
            groups[k] = (g, p["source_sha"], block)
    rows = {}
    seen = set()
    deferred = []
    for name in ("single_take", "long_form_pilot"):
        for line in lines(src / (name + ".jsonl")):
            r = json.loads(line)
            v, t, l = r["voice"], r["text"], r["lang"]
            key = r["id"]
            require(
                key == digest(encode([RUN, l, v, t]).encode())
                and key not in rows
                and r["allow_split"] is False,
                "Identity mismatch",
            )
            uses = []
            for occ in r["occurrences"]:
                if len(occ[-1]) < 2:
                    deferred.append(
                        {"id": key, "occurrence": occ, "voice": v, "text": t}
                    )
                    continue
                k = tuple(occ[:-1])
                g, sha, block = groups[k]
                require(
                    g["text"] == t
                    and g["units"] == occ[-1]
                    and l == k[2]
                    and (k, v) not in seen,
                    "Occurrence mismatch",
                )
                seen.add((k, v))
                jobs = [receipts[u, v] for u in g["units"]]
                flags = risks(g)
                if any(
                    s not in ("pending", "leased", "accepted")
                    or (s == "accepted" and (a >= 2 or not h))
                    for _, s, a, h in jobs
                ):
                    flags.append("receipt_check")
                uses.append(
                    {
                        "location": k[:4],
                        "tokens": k[4:],
                        "units": g["units"],
                        "source_sha": sha,
                        "block": block,
                        "receipts": jobs,
                        "flags": flags,
                    }
                )
            if not uses:
                continue
            flags = sorted({f for x in uses for f in x["flags"]})
            seconds = len(t) * stats[v][0]
            rows[key] = {
                "id": key,
                "lang": l,
                "voice": v,
                "reference": "esESm12-v1w" if v == "esESm12-v1" else v,
                "text": t,
                "characters": len(t),
                "lane": lane(flags),
                "flags": flags,
                "status": "offline_only",
                "allow_split": False,
                "retry": "whole_only",
                "proposed_max_new_tokens": round(95 + 1.55 * len(t)),
                "estimated_seconds": round(seconds, 2),
                "estimated_bytes": round(seconds * stats[v][1]),
                "requires": r["requires"]
                + [
                    "continuous_take_provenance",
                    "full_duration_alignment",
                    "all_lexical_tokens",
                    "no_repeats_or_clipping",
                    "listen_before_promotion",
                ],
                "occurrences": uses,
            }
    bylang = defaultdict(set)
    for r in rows.values():
        bylang[r["lang"]].add(r["voice"])
    require(
        seen == {(k, v) for k in groups for v in bylang[k[2]]}
        and set(stats) == set.union(*bylang.values()),
        "Voice coverage",
    )
    require(
        len(groups) + len(holds) == sum(meta["split_groups"].values()), "Missing splits"
    )
    sample = []
    for v in sorted(stats):
        pool = [
            r for r in rows.values() if r["voice"] == v and r["lane"] == "first_batch"
        ]
        for target in (280, 380, 500, 700):
            chosen = min(pool, key=lambda r: (abs(r["characters"] - target), r["id"]))
            sample.append(chosen)
            pool.remove(chosen)
    write(out, "preflight", sample)
    write(out, "regeneration", rows.values())
    write(out, "review", holds)
    write(out, "blocks", blocks.values())
    write(out, "non_split", deferred)
    pairs = json.loads((default / "phase-a2/pairs.json").read_text())
    log = (default / "phase-a2/generation.log").read_text()
    times = [float(x) for x in re.findall(r"^whole \d+ ([0-9.]+) ", log, re.MULTILINE)]
    require(len(times) == 2 and len(pairs) == 8, "Recheck timing baseline")
    speeds = [
        sum(len(p["text"]) for p in batch) / s
        for batch, s in zip([pairs[:5], pairs[5:]], times)
    ]

    def summary(items):
        n = sum(r["characters"] for r in items)
        hours = [round(n / x / 3600, 2) for x in sorted(speeds, reverse=True)]
        return {
            "jobs": len(items),
            "uses": sum(len(r["occurrences"]) for r in items),
            "characters": n,
            "audio_hours": round(sum(r["estimated_seconds"] for r in items) / 3600, 2),
            "flac_GiB": round(sum(r["estimated_bytes"] for r in items) / 2**30, 2),
            "gpu_hours": hours,
            "illustrative_USD": [round(h * a, 2) for h, a in zip(hours, rates)],
            "above_575": sum(r["proposed_max_new_tokens"] > 575 for r in items),
            "above_30s": sum(r["estimated_seconds"] > 30 for r in items),
        }

    data = list(rows.values())
    report = {
        "run": RUN,
        "receipt_snapshot": stamp,
        "source_snapshot": meta["snapshot"],
        "source_sha": digest((src / "manifest.json").read_bytes()),
        "planner": digest(Path(__file__).read_bytes()),
        "split_locations": len(groups) + len(holds),
        "staged_locations": len(groups),
        "review_locations": len(holds),
        "blocks": len(blocks),
        "neighbor_slots": sum(
            m["action"] == "preserve_neighbor"
            for b in blocks.values()
            for m in b["members"]
        ),
        "non_split_uses": len(deferred),
        "voices": len(stats),
        "max_chars": max(r["characters"] for r in data),
        "pilot_chars_per_second": speeds,
        "historical_rates": rates,
        "all": summary(data),
        "preflight": summary(sample),
        "complete_original_sets": sum(
            all(j[1] == "accepted" for j in x["receipts"])
            for r in data
            for x in r["occurrences"]
        ),
        "lanes": {
            k: summary([r for r in data if r["lane"] == k])
            for k in sorted({r["lane"] for r in data})
        },
        "languages": {
            l: summary([r for r in data if r["lang"] == l]) for l in sorted(bylang)
        },
        "overlapping_flags": Counter(f for r in data for f in r["flags"]),
        "receipt_states": Counter(
            s for r in data for x in r["occurrences"] for j, s, a, h in x["receipts"]
        ),
        "hashes": {p.name: digest(p.read_bytes()) for p in out.glob("*.jsonl")},
    }
    (out / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(encode(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.destination.exists():
        parser.error("Use a new destination")
    with tempfile.TemporaryDirectory(dir=args.destination.parent) as tmp:
        folder = Path(tmp) / "plan"
        folder.mkdir()
        build(args.source, folder)
        folder.rename(args.destination)
