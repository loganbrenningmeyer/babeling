"""Run with python3 from the repo. Use --reuse only for a previously exported snapshot."""

import csv
import hashlib
import json
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[2]
out = root / "work/split-reconciliation"
out.mkdir(parents=True, exist_ok=True)
snap = out / "snapshot.jsonl"
if "--reuse" not in sys.argv:
    tmp = snap.with_suffix(".tmp")
    with tmp.open("wb") as f:
        subprocess.run(
            [here / "local-db", "-qAtf", Path(__file__).with_suffix(".sql")],
            stdout=f,
            check=True,
        )
    tmp.replace(snap)
queue = root / "outputs/audio-sentence-24"
jobs = {}
with closing(
    sqlite3.connect((queue / "queue.db").as_uri() + "?mode=ro", uri=True)
) as db:
    for j, v, l, t, state, h, receipt in db.execute(
        "select j.id,j.voice,u.lang,u.text,j.state,j.sha,t.sha from jobs j join units u on u.id=j.unit left join takes t on t.job=j.id"
    ):
        assert (v, l, t) not in jobs
        jobs[v, l, t] = (j, state, h)
        if state == "accepted":
            assert h == receipt
            path = queue / "masters" / h[:2] / h[2:4] / (h + ".flac")
            assert hashlib.sha256(path.read_bytes()).hexdigest() == h, j
inventory = {}
for r in map(
    json.loads, (root / "outputs/audio-first/phase-a5-2/inventory.jsonl").open()
):
    inventory[r["voice"], r["lang"], r["text"]] = r
spans = defaultdict(list)
rules = {}
orig = {}
whole = {}
regen = {}
linked = set()
batches = []
rows = 0
seen = set()
voices = defaultdict(set)
results = []
raw = defaultdict(dict)
states = Counter()
for tag, *args in map(json.loads, snap.open()):
    if tag == "batch":
        batches.append(args)
    elif tag == "span":
        book, page, lang, a, b, u, ids = args
        key = (book, page, lang)
        spans[key].append((a, b, u))
        assert len(ids) == b - a
        for i, sid in enumerate(ids, a):
            if sid is None:
                continue
            if sid not in raw[key]:
                raw[key][sid] = [i, i + 1, set()]
            x = raw[key][sid]
            x[0] = min(x[0], i)
            x[1] = max(x[1], i + 1)
            x[2].add((a, b, u))
    elif tag == "rule":
        book, page, lang, par, g = args
        rules[book, page, lang, par, *g["tokens"]] = g
    elif tag == "take":
        campaign, j, v, l, u, t, h, occs = args
        k = v, l, t
        if campaign == "original":
            orig[v, u] = j
            whole[k] = j
        else:
            assert campaign == "sentence-v1" and jobs[k] == (j, "accepted", h)
            regen[k] = j
            for o in occs:
                linked.add((*o["location"], *o["tokens"], v, j))
    else:
        assert tag == "row"
        book, page, lang, par, v, items = args
        rows += 1
        voices[book, page, lang, par].add(v)
        loc = book, page, lang, par
        for x in items:
            a, b = x["tokens"]
            address = (*loc, a, b)
            assert (*address, v) not in seen
            seen.add((*address, v))
            states[x["state"]] += 1
            parts = sorted(y for y in spans[loc[:3]] if y[0] < b and y[1] > a)
            g = rules.get(address, {})
            if len(parts) < 2 or x["state"] == "silent":
                continue
            assert all(orig.get((v, u)) for _, _, u in parts)
            t = x["text"]
            k = v, lang, t
            take = x.get("take") or ["", ""]
            if k in regen:
                status = (
                    "regenerated"
                    if take[:2] == ["sentence-v1", regen[k]]
                    else "regenerated_elsewhere"
                )
            elif k in whole:
                status = "existing_original"
            else:
                status = "missing"
            inv = inventory.get(k, {})
            shared = parts[0][0] < a or parts[-1][1] > b
            reason = inv.get("prior") or inv.get("status", "outside_inventory")
            job = jobs.get(k, ("", "never_queued", ""))
            results.append(
                {
                    "book": book,
                    "page": page,
                    "language": lang,
                    "paragraph": par,
                    "start": a,
                    "end": b,
                    "voice": v,
                    "status": status,
                    "queue": job[1],
                    "job": job[0],
                    "linked": (*address, v, job[0]) in linked,
                    "original_whole": whole.get(k, ""),
                    "selection": x["state"],
                    "audit_bucket": reason,
                    "action": g.get("action", "baseline"),
                    "shared": shared,
                    "units": " ".join(str(u) for _, _, u in parts),
                    "source_jobs": " ".join(
                        str(orig.get((v, u), "missing")) for _, _, u in parts
                    ),
                    "cuts": " ".join(str(y[0]) for y in parts[1:]),
                    "candidate": inv.get("id", ""),
                    "text": t,
                }
            )
assert len(batches) == 1 and batches[0][1] == rows
assert len(regen) == sum(job[1] == "accepted" for job in jobs.values())


def write(name, data):
    data = list(data)
    if not data:
        return
    with (out / (name + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)


results.sort(key=lambda x: tuple(list(x.values())[:7]))
missing = [x for x in results if x["status"] == "missing"]
write("all-splits", results)
write("remaining", missing)


def unique(x):
    return x["language"], x["voice"], x["text"]


groups = defaultdict(list)
for x in missing:
    groups[unique(x)].append(x)
write(
    "unique-prompts",
    [
        {
            "language": l,
            "voice": v,
            "text": t,
            "occurrences": len(rr),
            "bucket": rr[0]["audit_bucket"],
            "candidate": rr[0]["candidate"],
        }
        for (l, v, t), rr in sorted(groups.items())
    ],
)


def pos(x):
    return x["book"], x["page"], x["language"], x["start"], x["end"]


final = {pos(x) for x in results}
original = {
    (*key, a, b)
    for key, sids in raw.items()
    for a, b, parts in sids.values()
    if len(parts) > 1
}
write(
    "boundary-changes",
    [
        {
            "book": b,
            "page": p,
            "language": l,
            "start": a,
            "end": z,
            "boundary": "original_only" if k in original else "corrected_only",
        }
        for k in sorted(original ^ final)
        for b, p, l, a, z in [k]
    ],
)


def summary(data):
    return {
        "status": dict(Counter(x["status"] for x in data)),
        "positions": len(set(map(pos, data))),
        "prompts": len(set(map(unique, data))),
    }


stats = {
    "batch": batches,
    "books": len({k[0] for k in spans}),
    "sentence_voice_rows": len(seen),
    "jobs": len(jobs),
    "original_positions": len(original),
    "original_only": len(original - final),
    "corrected_only": len(final - original),
    "all": summary(results),
    "missing": summary(missing),
    "buckets": dict(Counter(x["audit_bucket"] for x in missing)),
    "selection": dict(Counter(x["selection"] for x in missing)),
    "queue": dict(Counter(x["queue"] for x in missing)),
    "languages": {
        l: summary([x for x in missing if x["language"] == l])
        for l in sorted({x["language"] for x in results})
    },
}
print(json.dumps(stats, ensure_ascii=False))
(out / "summary.json").write_text(json.dumps(stats, indent=2))

# Independently reconstruct the uncorrected reader sentences from frozen page text.
reader = []
amp = {"en": "and", "de": "und", "es": "y", "it": "e", "fr": "et"}
for book, page, lang, par, text, chunks, starts, offsets in map(
    json.loads, (root / "outputs/audio-first/split-audit/verified.jsonl").open()
):
    base = chunks[0][2]
    for a, b in zip(starts, starts[1:] + [len(text)]):
        start, end = base + offsets.index(a), base + offsets.index(b)
        k = book, page, lang, start, end
        if (
            sum(
                left < end and right > start
                for left, right, _ in spans[book, page, lang]
            )
            < 2
        ):
            continue
        phrase = text[a:b].strip().replace("&", amp[lang])
        for v in sorted(voices[book, page, lang, par]):
            key = v, lang, phrase
            reader.append(
                {
                    "book": book,
                    "page": page,
                    "language": lang,
                    "paragraph": par,
                    "start": start,
                    "end": end,
                    "voice": v,
                    "corrected_boundary": k in final,
                    "job": regen.get(key, ""),
                    "existing_original": whole.get(key, ""),
                    "text": phrase,
                }
            )
verified = {pos(x) for x in reader}
write(
    "reader-boundary-discrepancies",
    [
        {
            "book": b,
            "page": p,
            "language": l,
            "start": a,
            "end": z,
            "boundary": "sentence_ids" if k in original else "verified_reader",
        }
        for k in sorted(original ^ verified)
        for b, p, l, a, z in [k]
    ],
)
stats["verified_reader_positions"] = len(verified)
write("original-reader-splits", reader)
gaps = [x for x in reader if not x["job"] and not x["existing_original"]]
write("original-reader-remaining", gaps)
stats["original_missing"] = {
    "positions": len({pos(x) for x in gaps}),
    "occurrences": len(gaps),
    "prompts": len(set(map(unique, gaps))),
}
assert all(x["linked"] for x in results if x["status"] == "regenerated")
assert {x["job"] for x in results if x["linked"]} == set(regen.values())
assert (
    len(
        [
            x
            for x in missing
            if x["book"] == "arsene-lupin-gentleman-cambrioleur"
            and x["page"] == 18
            and x["start"] == 136
            and x["end"] == 196
            and x["language"] == "fr"
        ]
    )
    == 2
)
write(
    "by-book",
    [
        {
            "book": b,
            "language": l,
            "split_occurrences": len(rr),
            "missing_occurrences": len(mm),
            "missing_positions": len(set(map(pos, mm))),
            "missing_prompts": len(set(map(unique, mm))),
        }
        for b, l in sorted({(x["book"], x["language"]) for x in results})
        for rr in [[x for x in results if x["book"] == b and x["language"] == l]]
        for mm in [[x for x in rr if x["status"] == "missing"]]
    ],
)
print(stats["original_missing"])
(out / "summary.json").write_text(json.dumps(stats, indent=2))
