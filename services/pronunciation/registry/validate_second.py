"""Offline validation after reconcile_splits.py. Only stage in a disposable memory DB."""

import base64
import csv
import io
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
import wave
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sentence_queue as q
from regenerate_first import risks

audit = q.default.parents[1] / "work/split-reconciliation"
if not __debug__:
    raise RuntimeError("Audit requires Python assertions enabled")
if sys.argv[1:] not in (
    [],
    ["--combined"],
    ["--resolve"],
    ["--context"],
    ["--autonomous"],
):
    raise SystemExit("Unknown audit mode")
automated = sys.argv[1:] == ["--autonomous"]
contextual = automated or sys.argv[1:] == ["--context"]
resolving = contextual or sys.argv[1:] == ["--resolve"]
combined = resolving or sys.argv[1:] == ["--combined"]
out = audit / ("combined" if combined else "second")
if resolving:
    out = audit / ("context" if contextual else "resolution")
if automated:
    import os

    os.umask(0o077)
    out = audit / "autonomous" / "trial"
out.mkdir(exist_ok=True)


def rows(file):
    with file.open() as f:
        yield from map(json.loads, f)


def write(name, data):
    with (out / f"{name}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)


def addr(x):
    return (*x["location"], *x["tokens"])


def key(x):
    return (
        x["book"],
        int(x["page"]),
        x["language"],
        int(x["paragraph"]),
        int(x["start"]),
        int(x["end"]),
    )


def digest(f):
    return q.digest(f.read_bytes())


q.release()
refs = json.loads((q.pilot / "optimize/abc/private/input").read_text())["refs"]
speeds = q.pace()
for v in speeds:
    ref = v + "w" if v == "esESm12-v1" else v
    audio, transcript, language = refs[ref]
    with wave.open(io.BytesIO(base64.b64decode(audio, validate=True))) as f:
        assert (
            transcript
            and language
            and f.getnframes()
            and f.readframes(f.getnframes()).strip(b"\0")
        )
base = q.default / "phase-a5-2"
meta = json.loads((base / "manifest.json").read_text())
assert meta["run"] == q.RUN
for name in ["inventory.jsonl", "overlay.jsonl", "holds.jsonl", "receipt_holds.jsonl"]:
    assert digest(base / name) == meta["hashes"][name]
inv = {x["id"]: x for x in rows(base / "inventory.jsonl")}
old = q.default / "phase-a3"
assert (
    digest(old / "regeneration.jsonl")
    == json.loads((old / "manifest.json").read_text())["hashes"]["regeneration.jsonl"]
)
prior = {x["id"]: x for x in rows(old / "regeneration.jsonl")}
overlays = {tuple(x["location"]): x for x in rows(base / "overlay.jsonl")}
with (audit / "remaining.csv").open() as f:
    missing = list(csv.DictReader(f))
groups = defaultdict(list)
for x in missing:
    groups[q.identity(x["language"], x["voice"], x["text"])].append(x)
needed = {key(x)[:4] for x in missing}
selected = {}
page_pars = defaultdict(set)
rules = {}
source_ids = {int(j) for x in missing for j in x["source_jobs"].split()}
registry = {}
for tag, *args in rows(audit / "snapshot.jsonl"):
    if tag == "take" and args[0] == "original" and args[1] in source_ids:
        registry[args[1]] = (args[4], args[2], args[6])
    if tag == "row":
        page_pars[tuple(args[:3])].add(args[3])
    if tag == "row" and tuple(args[:4]) in needed:
        selected[tuple(args[:5])] = args[-1]
    if tag == "rule" and tuple(args[:4]) in needed:
        rules[(*args[:4], *args[-1]["tokens"])] = args[-1]
with closing(q.readonly(q.default)) as db:
    assert (
        db.execute("select value from meta where key='signature'").fetchone()[0]
        == q.RUN
    )
    rates = {
        v: s / c
        for v, c, s in db.execute(
            """select voice,sum(length(text)),sum(seconds) from jobs j join units u on j.unit=u.id where j.kind='passage' and state='accepted' and length(text)>=100 group by voice"""
        )
    }
    receipts = {
        j: (u, v, s, n, h)
        for j, u, v, s, n, h in db.execute(
            "select id,unit,voice,state,attempt,sha from jobs where kind='passage'"
        )
    }
for j in source_ids:
    unit, voice, state, n, h = receipts[j]
    assert registry[j] == (unit, voice, h)
sandbox = sqlite3.connect(":memory:")
with closing(q.readonly(q.FOLDER)) as live:
    live.backup(sandbox)
q.check(sandbox)
existing = set(
    sandbox.execute(
        "select j.id,j.sha,t.sha from jobs j join takes t on t.job=j.id where state='accepted'"
    )
)
assert not set(groups).intersection(
    r[0]
    for r in sandbox.execute(
        "select candidate from sentences join jobs on jobs.id=sentences.job where not (? and jobs.state='pending')",
        (combined,),
    )
)
records = {}
report = {}
blocks = defaultdict(set)
uses = []
for cid, items in groups.items():
    x = items[0]
    v = x["voice"]
    t = x["text"]
    lang = x["language"]
    prior_record = prior.get(cid)
    info = inv.get(cid)
    flags = set()
    blockers = set()
    if not info:
        blockers.add("outside_inventory")
    else:
        assert (
            info["voice"] == v
            and info["text"] == t
            and info["lang"] == lang
            and info["retry"] == "whole_only"
            and not info["allow_split"]
        )
        flags.update(info["flags"])
        occs = {addr(o): o for o in info["occurrences"]}
        if set(occs) != {key(i) for i in items}:
            blockers.add("inventory_scope")
    reference = v + "w" if v == "esESm12-v1" else v
    if info and info["reference"] != reference:
        blockers.add("reference")
    seconds = max(
        len(t) * rates[v],
        len(t) * speeds[v],
        (prior_record or {}).get("estimated_seconds", 0),
    )
    if seconds > 46 or len(t) > 713:
        flags.add("duration")
    if re.search(r"(?:[A-Z]\.\s*){2,}", t):
        flags.add("initials")
    flags.update(risks({"text": t}))
    occurrences = []
    for r in items:
        loc = key(r)[:4]
        a, b = key(r)[4:]
        units = list(map(int, r["units"].split()))
        jobs = list(map(int, r["source_jobs"].split()))
        rec = []
        for u, j in zip(units, jobs, strict=True):
            unit, voice, state, n, h = receipts[j]
            assert (unit, voice) == (u, v)
            if state != "accepted" or n >= 2 or not h:
                blockers.add("receipt")
            rec.append([j, state, n, h])
        if r["selection"] != "needs_whole_take":
            blockers.add(r["selection"])
        block = ""
        neighbors = []
        if info and key(r) in occs:
            o = occs[key(r)]
            g = rules[key(r)]
            overlay = overlays[loc]
            assert (
                g["text"] == t
                and g["units"] == units == o["units"]
                and g["source_sha"] == o["source_sha"] == overlay["source_sha"]
            )
            assert any(
                z["tokens"] == [a, b] and z["text"] == t and z["action"] == "whole_take"
                for z in overlay["groups"]
            )
            if g.get("edited"):
                blockers.add("edited_text")
            atom = g.get("atomic_tokens")
            assert atom == o.get("atomic_tokens")
            if atom:
                flags.add("shared_block")
                block = q.digest(json.dumps([loc, v, atom]).encode())
                blocks[block].add(cid)
                cursor = atom[0]
                for sibling in selected[(*loc, v)]:
                    i, j = sibling["tokens"]
                    if i >= atom[1] or j <= atom[0]:
                        continue
                    assert i == cursor and j <= atom[1]
                    cursor = j
                    if [i, j] == [a, b]:
                        continue
                    state = sibling["state"]
                    neighbors.append(f"{i}-{j}:{state}")
                    if state == "needs_whole_take":
                        dep = q.identity(lang, v, sibling["text"])
                        if dep not in groups:
                            blockers.add("uncovered_neighbor")
                        else:
                            blocks[block].add(dep)
                    elif state not in ("process", "silent", "process_cut"):
                        flags.add("neighbor_review")
                assert cursor == atom[1]
            elif r["shared"] == "True":
                blockers.add("missing_block")
            occurrences.append(dict(o, receipts=rec, block=block or None))
        uses.append(dict(id=cid, **r, block=block, neighbors=" | ".join(neighbors)))
    if flags - {
        "duration",
        "shared_block",
        "boundary_check",
        "initials",
        "beyond_pilot",
        "neighbor_review",
    }:
        blockers.add("other_flag")
    lane = "shared_block" if "shared_block" in flags else "first_batch"
    record = {
        "id": cid,
        "lang": lang,
        "voice": v,
        "text": t,
        "reference": reference,
        "characters": len(t),
        "estimated_seconds": round(seconds, 4),
        "lane": lane,
        "flags": sorted(flags - {"neighbor_review"}),
        "allow_split": False,
        "status": "offline_only",
        "retry": "whole_only",
        "occurrences": occurrences,
    }
    if not blockers:
        q.validate(record)
        if q.hold(record, speeds, True) and not flags.intersection(
            {"duration", "initials", "boundary_check", "beyond_pilot"}
        ):
            blockers.add("controller")
    if blockers:
        bucket = "source_review"
    elif flags.intersection({"duration", "beyond_pilot"}):
        bucket = "length"
    elif flags.intersection({"initials", "boundary_check"}):
        bucket = "boundary"
    elif "shared_block" in flags:
        bucket = "shared"
    else:
        bucket = "standalone"
    records[cid] = record
    report[cid] = {
        "id": cid,
        "route": bucket,
        "language": lang,
        "voice": v,
        "reference": reference,
        "chars": len(t),
        "original_s": round(len(t) * rates[v], 2),
        "pilot_s": round(len(t) * speeds[v], 2),
        "max_s": round(seconds, 2),
        "flags": " ".join(sorted(flags | blockers)),
        "prior": x["audit_bucket"],
        "occurrences": len(items),
        "text": t,
    }
if resolving:
    from resolve_holds import resolve

    hold_results = resolve(
        audit, base, report, records, groups, key, q, speeds, sandbox
    )

if contextual:
    from context_review import review

    review(
        audit, report, records, groups, key, q, speeds, receipts, hold_results, write
    )

if automated:
    import campaign_replay

    replay = campaign_replay.apply(
        out, records, report, hold_results, receipts, selected, blocks, speeds, sandbox
    )

# Keep a shared component together when multiple missing prompts depend on it.
changed = True
while changed:
    changed = False
    for members in blocks.values():
        if any(report[m]["route"] not in ("shared", "standalone") for m in members):
            for m in members:
                if report[m]["route"] in ("shared", "standalone"):
                    report[m]["route"] = "dependent"
                    changed = True


# Treat every connected same-voice block as one decision, even across repeat uses.
def propagate(route, target):
    changed = True
    while changed:
        changed = False
        for members in blocks.values():
            if any(report[m]["route"] == route for m in members):
                for m in members:
                    if report[m]["route"] in target:
                        report[m]["route"] = route
                        changed = True


batch = json.loads((audit / "summary.json").read_text())["batch"][0][0]
manifests = q.default.parent / "audio-registry/consolidated/mfa-only" / batch
available = set(manifests.glob("*.json"))
evidence = {}
assert re.fullmatch("[a-f0-9]{64}", batch)
quality = {}
sql = f"""select json_build_array(manifest,par,decisions->'sentence') from audio_quality
where batch='{batch}' and policy='mfa-only-dual-v2'"""
for line in subprocess.check_output(
    [Path(__file__).with_name("local-db"), "-qAtc", sql], text=True
).splitlines():
    fingerprint, par, decisions = json.loads(line)
    quality[fingerprint, par] = {
        (i, j): (status, reason) for i, j, status, reason in decisions
    }
recipes = Counter()
for u in uses:
    cid = u["id"]
    if report[cid]["route"] != "shared":
        continue
    book, page, lang, par, a, b = key(u)
    voice = u["voice"]
    atom = rules[key(u)]["atomic_tokens"]
    page_id = [book, lang, voice, page]
    path = manifests / (
        q.digest(
            json.dumps(page_id, ensure_ascii=False, separators=(",", ":")).encode()
        )
        + ".json"
    )
    siblings = selected[book, page, lang, par, voice]
    checks = {}
    if path in available:
        raw = path.read_bytes()
        data = json.loads(raw)
        checks = quality.get((q.digest(raw), par), {})
        assert data["page"] == page_id
        recipes[data["recipe"]] += 1
        pars = sorted(page_pars[book, page, lang])
        assert len(pars) == len(data["rows"])
        results = data["rows"][pars.index(par)][-len(siblings) - 1 : -1]
        assert len(results) == len(siblings)
    else:
        results = [None] * len(siblings)
    for sibling, result in zip(siblings, results):
        i, j = sibling["tokens"]
        if not (atom[0] <= i < j <= atom[1]) or sibling["state"] in (
            "silent",
            "needs_whole_take",
        ):
            continue
        state = "pending"
        if result:
            if "hold" in result:
                state = "held"
            elif result.get("clips"):
                assert all(
                    i <= lo < hi <= j
                    for clip in result["clips"]
                    for lo, hi in clip["tokens"]
                )
                state = "rendered"
        status, why = checks.get((i, j), ("pending", ""))
        if status == "failed":
            state = "held"
        elif state == "rendered" and status == "pending":
            state = "pending"
        evidence[u["block"], i, j] = {
            "quality": status,
            "quality_reason": why,
            "block": u["block"],
            "book": book,
            "page": page,
            "language": lang,
            "paragraph": par,
            "voice": voice,
            "start": i,
            "end": j,
            "state": state,
            "reason": (result or {}).get("hold", ""),
            "text": sibling["text"],
        }
for state, route in [
    ("held", "neighbor_hold"),
    ("pending", "neighbor_pending"),
    ("rendered", "neighbor_listen"),
]:
    for e in evidence.values():
        if e["state"] == state:
            for cid in blocks[e["block"]]:
                if report[cid]["route"] == "shared":
                    report[cid]["route"] = route
    propagate(route, {"shared"})
for r in report.values():
    if r["route"] == "shared":
        r["route"] = "paired"
for u in uses:
    u["route"] = report[u["id"]]["route"]
if resolving:
    for cid, decision in hold_results.items():
        decision["route"] = report[cid]["route"]
        decision["eligible"] = decision["route"] in (
            "standalone",
            "paired",
            "neighbor_pending",
            "neighbor_listen",
            "neighbor_hold",
        )
        decision["blocking_ids"] = " ".join(
            sorted(
                {
                    k
                    for members in blocks.values()
                    if cid in members
                    for k in members
                    if report[k]["route"] in ("boundary", "length", "source_review")
                }
            )
        )
    write("decisions", list(hold_results.values()))
write("neighbors", list(evidence.values()))
write(
    "recommended",
    [r for r in report.values() if r["route"] in ("standalone", "paired")],
)
write(
    "recommended-locations", [u for u in uses if u["route"] in ("standalone", "paired")]
)
assert all(
    len({report[m]["route"] for m in members}) == 1
    for members in blocks.values()
    if any(report[m]["route"] == "paired" for m in members)
)
print("evidence", Counter(e["state"] for e in evidence.values()), recipes)

write("occurrences", uses)
write("candidates", list(report.values()))
for route in sorted({r["route"] for r in report.values()}):
    subset = [r for r in report.values() if r["route"] == route]
    write(route, subset)
    print(
        route,
        len(subset),
        sum(r["chars"] for r in subset),
        Counter(r["flags"] for r in subset).most_common(6),
    )
print(
    "Lupin",
    [
        (u["route"], u["voice"])
        for u in uses
        if u["book"].startswith("arsene")
        and u["page"] == "18"
        and u["start"] == "136"
        and u["language"] == "fr"
    ],
)
trials = []
for lanes in [
    ("standalone",),
    ("standalone", "paired"),
    ("standalone", "paired", "neighbor_listen"),
    ("standalone", "paired", "neighbor_listen", "neighbor_pending", "neighbor_hold"),
]:
    selection = {
        cid: json.dumps(records[cid], ensure_ascii=False)
        for cid, r in report.items()
        if r["route"] in lanes
    }
    if not selection:
        continue
    with tempfile.TemporaryDirectory() as tmp:
        plan = Path(tmp)
        data = plan / "regeneration.jsonl"
        data.write_text("\n".join(selection.values()) + "\n")
        (plan / "manifest.json").write_text(
            json.dumps({"run": q.RUN, "hashes": {data.name: digest(data)}})
        )
        ids = plan / "ids.txt"
        ids.write_text("\n".join(selection))
        loaded, _ = q.selection(plan, ids if len(lanes) > 1 else None)
        assert loaded == selection
    if combined and "neighbor_hold" in lanes:
        (out / "combined.jsonl").write_text("\n".join(selection.values()) + "\n")
    if lanes == ("standalone", "paired"):
        (out / "recommended.jsonl").write_text("\n".join(selection.values()) + "\n")
    trials.append(
        {
            "routes": " ".join(lanes),
            "prompts": len(selection),
            "characters": sum(len(records[k]["text"]) for k in selection),
            "hours": round(
                sum(records[k]["estimated_seconds"] for k in selection) / 3600, 2
            ),
        }
    )
    sandbox.execute("savepoint trial")
    q.stage(sandbox, selection)
    assert sandbox.execute(
        "select count(*) from jobs where state='pending'"
    ).fetchone()[0] == len(selection)
    assert existing == set(
        sandbox.execute(
            "select j.id,j.sha,t.sha from jobs j join takes t on t.job=j.id where state='accepted'"
        )
    )
    sandbox.execute("rollback to trial")
    sandbox.execute("release trial")
    print("dry run", lanes, len(selection))
sandbox.close()
write("trials", trials)
print(trials)
assert sum(r["occurrences"] for r in report.values()) == len(missing)
(out / "validation.json").write_text(
    json.dumps(
        {
            "batch": batch,
            "recipes": recipes,
            "routes": Counter(x["route"] for x in report.values()),
            "trials": trials,
            "accepted_preserved": len(existing),
            "remaining_sha": digest(audit / "remaining.csv"),
        },
        indent=2,
    )
)

if automated:
    campaign_replay.finish(out, replay, blocks, write)
elif resolving:
    from resolve_holds import summarize

    summarize(out, audit, hold_results, uses, write)
