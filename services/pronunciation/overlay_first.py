"""A.5.2 offline pronunciation overlay. Never enqueue jobs or publish media."""

import argparse
import csv
import json
import re
import tempfile
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path

from reconcile_first import encode, rewrite
from repair_first import (
    PINS,
    RUN,
    WORD,
    default,
    digest,
    location,
    prompt,
    require,
    snapshot,
)
from sentence_queue import identity, pace, readonly, validate

BASE = "status-reconciliation"
REVIEW = "phase-a5-1/final"
PINS52 = {
    BASE
    + "/manifest.json": "68a1b03f418c45c269ae86ee8694236eae8cc2d0bb7ae4b0f5c9eb1232d8594f",
    REVIEW
    + "/summary.json": "6780c0ba3cea34e6fbeb720aa2faa22f5b2aaefda3f51996f66b56a878015bcb",
    "phase-a3/manifest.json": "c477a934a68073c819844d418a9f6982479f59870d3bc5ba63f658555492f3a6",
}


def records(path):
    with path.open() as f:
        yield from map(json.loads, f)


def check_inputs(root):
    hashes = {**PINS, **PINS52}
    for name, h in hashes.items():
        require(digest((root / name).read_bytes()) == h, name)
    for folder, manifest, names in [
        (BASE, "manifest.json", ["overlay.jsonl"]),
        (REVIEW, "summary.json", ["edges.jsonl", "decisions.csv"]),
        ("phase-a3", "manifest.json", ["regeneration.jsonl", "non_split.jsonl"]),
    ]:
        m = json.loads((root / folder / manifest).read_text())
        for name in names:
            require(
                digest((root / folder / name).read_bytes()) == m["hashes"][name], name
            )


def sentence_snapshot(folder):
    with closing(readonly(folder)) as db:
        db.execute("begin")
        meta = dict(
            db.execute("select key,value from meta where key in ('signature','scope')")
        )
        require(
            meta == {"signature": RUN, "scope": "sentence-v1"}, "Wrong sentence catalog"
        )
        stamp = datetime.now(UTC).isoformat()
        jobs = {}
        for (
            key,
            line,
            j,
            v,
            t,
            l,
            state,
            h,
            take,
            ref,
            selected,
        ) in db.execute("""select s.candidate,s.record,s.job,j.voice,u.text,u.lang,j.state,j.sha,t.sha,t.reference,s.selected
   from sentences s join jobs j on s.job=j.id join units u on u.id=j.unit left join takes t on t.job=j.id order by s.job"""):
            r = json.loads(line)
            validate(r)
            require(key == r["id"] == identity(l, v, t), "Sentence identity drift")
            if state == "accepted":
                require(
                    h and h == take and ref == r["reference"],
                    "Sentence provenance drift",
                )
            jobs[key] = {
                "job": j,
                "state": state,
                "master": h,
                "selected": bool(selected),
                "occurrences": r["occurrences"],
            }
        require(
            len(jobs) == db.execute("select count(*) from sentences").fetchone()[0],
            "Missing sentence job",
        )
    return stamp, jobs


def regroup(raw, cs, offsets, p, edge):
    """Use A.1 word owners and A.5.1 char offsets. Token intervals stay page-relative."""
    lang = p["location"][2]
    require(p["source_sha"] == digest(raw.encode()), "Stale paragraph")
    require(
        offsets[0] == 0
        and offsets[-1] == len(raw)
        and all(a < b for a, b in pairwise(offsets)),
        "Offsets",
    )
    require(
        all(c[2] < c[3] for c in cs) and all(x[3] == y[2] for x, y in pairwise(cs)),
        "Physical span drift",
    )
    base = cs[0][2]
    token = {a: base + i for i, a in enumerate(offsets)}
    original = {g["chars"][0] for g in p["groups"]}
    add = set(edge["add"]) if edge else set()
    drop = set(edge["remove"]) if edge else set()
    require(
        0 in original
        and not add & original
        and drop <= original
        and (add | drop) <= token.keys()
        and not (add | drop) & {0, len(raw)},
        "Unsafe edge",
    )
    limits = sorted((original - drop) | add | {len(raw)})
    edits = list(p["edits"].values())
    require(not any(a < i < b for a, b, _ in edits for i in limits), "Split edit")
    corrected, owners = rewrite(raw, edits)
    words = p["words"]
    matches = list(WORD.finditer(corrected))
    require(len(matches) == len(words), "Word count")
    for m, w in zip(matches, words, strict=True):
        a, b = owners[m.start()][0], owners[m.end() - 1][1]
        lo, hi = w["tokens"]
        require(
            w["chars"] == [a, b]
            and w["text"] == prompt(m[0], lang)
            and base <= lo < hi <= token[len(raw)]
            and offsets[lo - base] <= a < offsets[lo - base + 1]
            and offsets[hi - base - 1] < b <= offsets[hi - base],
            "Word owner drift",
        )
    groups = []
    start = 0
    blocks = []
    physical = {i for i, *_ in cs}
    for a, b in pairwise(limits):
        lo, hi = token[a], token[b]
        local = [(i - a, j - a, v) for i, j, v in edits if a <= i < b and j <= b]
        phrase = prompt(rewrite(raw[a:b], local)[0], lang)
        end = start
        while end < len(words) and words[end]["chars"][0] < b:
            x, y = words[end]["tokens"]
            require(lo <= x < y <= hi, "Word crosses edge")
            end += 1
        require(
            WORD.findall(phrase) == [w["text"] for w in words[start:end]],
            "Changed lexical sequence",
        )
        affected = [(u, j, k) for _, u, j, k in cs if u and j < hi and k > lo]
        silent = start == end and not any(c.isalnum() for c in phrase)
        require(silent or (end > start and affected), "Missing speech")
        g = {
            "tokens": [lo, hi],
            "chars": [a, b],
            "words": [start, end],
            "text": phrase,
            "units": [u for u, j, k in affected],
            "shared": any(j < lo or k > hi for u, j, k in affected),
            "silent": silent,
            "edited": bool(local),
            "changed": a in add or b in add or any(a < x < b for x in drop),
        }
        if a in physical:
            blocks.append([])
        blocks[-1].append(g)
        groups.append(g)
        start = end
    require(
        start == len(words)
        and groups[0]["tokens"][0] == base
        and groups[-1]["tokens"][1] == cs[-1][3],
        "Incomplete coverage",
    )
    for block in blocks:
        if len(block) > 1:
            for g in block:
                g["atomic_tokens"] = [block[0]["tokens"][0], block[-1]["tokens"][1]]
    return groups


def receipt_blocks(groups, exceptions):
    """Propagate a suspect receipt only across the connected physical recording block."""
    return {
        tuple(g.get("atomic_tokens", g["tokens"]))
        for g in groups
        if exceptions.intersection(g["units"])
    }


def route(g, exact, units):
    if g["silent"]:
        return "silent"
    if exact is not None:
        return "check_exact"
    if (
        len(g["units"]) == 1
        and g["shared"]
        and not g["edited"]
        and g["text"] in units[g["units"][0]][2]
    ):
        return "check_isolation"
    return "whole_take"


def inventory(root, out):
    check_inputs(root)
    edges = {tuple(e["location"]): e for e in records(root / REVIEW / "edges.jsonl")}
    decisions = defaultdict(list)
    with (root / REVIEW / "decisions.csv").open() as f:
        for r in csv.DictReader(f):
            decisions[location(r)].append(r)
    require(set(edges) == set(decisions), "Decision coverage")
    holds = defaultdict(set)
    for loc, e in edges.items():
        require(
            e["state"] in ("validate", "blocked") and e["publish"] is False,
            "Bad review",
        )
        if e["state"] == "blocked":
            require(e["holds"], "Missing hold reason")
            holds[loc].update(e["holds"])
        for r in decisions[loc]:
            if r["next"] == "link_prose":
                holds[tuple(e["previous"])].add("adjacent_source")
    prior = {}
    for name in ("regeneration", "non_split"):
        for r in records(root / "phase-a3" / (name + ".jsonl")):
            prior[r["id"]] = r.get("lane", name)
    stamp, spans, units, jobs, voices, _ = snapshot(root)
    lookup = {v: k for k, v in units.items()}
    exceptions = {
        u
        for u, items in jobs.items()
        if units[u][1] == "passage"
        and any(
            state not in ("pending", "leased", "accepted")
            or state == "accepted"
            and (attempt >= 2 or not h)
            for _, _, state, attempt, h in items
        )
    }
    stamp2, queue = sentence_snapshot(root.parent / "audio-sentence-24")
    speeds = pace()
    baseline = {tuple(p["location"]): p for p in records(root / BASE / "overlay.jsonl")}
    require(edges.keys() <= baseline.keys(), "Missing A.1")
    wanted = set(baseline) | set(holds)
    counts = Counter()
    actions = Counter()
    dependent = Counter()
    queue_states = Counter()
    tasks = {}
    seen = set()
    accepted = Counter()
    with ExitStack() as stack:
        files = {
            name: stack.enter_context((out / (name + ".jsonl")).open("w"))
            for name in [
                "overlay",
                "holds",
                "isolation",
                "exact",
                "inventory",
                "dependencies",
                "queue_conflicts",
                "prior_recheck",
                "receipt_holds",
            ]
        }

        def emit(name, obj):
            print(encode(obj), file=files[name])

        for book, page, lang, par, raw, cs, sents, offsets in records(
            root / "split-audit/verified.jsonl"
        ):
            loc = book, page, lang, par
            if loc not in wanted:
                continue
            wanted.remove(loc)
            p = baseline.get(loc)
            e = edges.get(loc)
            raw_sha = digest(raw.encode())
            if p:
                require(p["source_sha"] == raw_sha, "Overlay drift")
            if e:
                require(e["source_sha"] == raw_sha, "Decision drift")
            for a, u, lo, hi in cs:
                require(offsets[lo - cs[0][2]] == a, "Source token drift")
                if u:
                    require(
                        spans[book, page, lang, lo] == (hi, u)
                        and units[u]
                        == (
                            lang,
                            "passage",
                            prompt(raw[a : offsets[hi - cs[0][2]]], lang),
                        ),
                        "Source span mismatch",
                    )
            flags = decisions[loc]
            if p and not holds.get(loc):
                # Whole-string ampersand expansion can fuse &c into andc/undc.
                fixed, _ = rewrite(raw, p["edits"].values())
                if "&" in fixed and WORD.findall(prompt(fixed, lang)) != [
                    w["text"] for w in p["words"]
                ]:
                    holds[loc].add("ampersand_word_fusion")
            if holds.get(loc):
                counts["review_blocked" if e else "additional_hold"] += 1
                emit(
                    "holds",
                    {
                        "location": loc,
                        "source_sha": raw_sha,
                        "reasons": sorted(holds[loc]),
                        "findings": p["findings"] if p else [],
                        "previous": e and e["previous"],
                        "publish": False,
                    },
                )
                for r in flags:
                    if r["next"] == "dependent":
                        dependent["blocked"] += 1
                        emit(
                            "dependencies",
                            {
                                "finding": int(r["finding"]),
                                "location": loc,
                                "action": "blocked",
                            },
                        )
                continue
            require(p and (e or not p["holds"]), "Unreviewed paragraph")
            groups = regroup(raw, cs, offsets, p, e)
            scope = "review" if e else "baseline"
            counts[scope] += 1
            if e:
                counts["added"] += len(e["add"])
                counts["removed"] += len(e["remove"])
                counts["changed_paragraphs"] += bool(e["add"] or e["remove"])
            counts["edits"] += len(p["edits"])
            suspect = receipt_blocks(groups, exceptions)
            for g in groups:
                exact = lookup.get((lang, "passage", g["text"]))
                if tuple(g.get("atomic_tokens", g["tokens"])) in suspect:
                    g["action"] = "receipt_hold"
                    actions[scope + "/receipt_hold"] += 1
                    emit(
                        "receipt_holds",
                        {
                            "location": loc,
                            "tokens": g["tokens"],
                            "atomic_tokens": g.get("atomic_tokens"),
                            "units": g["units"],
                            "receipts": {
                                u: jobs[u] for u in g["units"] if u in exceptions
                            },
                            "publish": False,
                        },
                    )
                    continue
                action = g["action"] = route(g, exact, units)
                actions[scope + "/" + action] += 1
                if action == "silent":
                    continue
                use = {
                    "location": loc,
                    "source_sha": raw_sha,
                    "scope": scope,
                    "tokens": g["tokens"],
                    "units": g["units"],
                    "atomic_tokens": g.get("atomic_tokens"),
                }
                if action in ("check_exact", "check_isolation"):
                    u = exact if action == "check_exact" else g["units"][0]
                    g["check_unit"] = u
                    receipts = [
                        {"job": j, "voice": v, "state": st, "attempt": a, "master": h}
                        for j, v, st, a, h in jobs[u]
                    ]
                    require(
                        {r["voice"] for r in receipts} == voices[lang], "Voice coverage"
                    )
                    accepted.update(
                        (
                            action
                            + "/"
                            + ("exception" if u in exceptions else r["state"])
                        )
                        for r in receipts
                    )
                    emit(
                        "exact" if action == "check_exact" else "isolation",
                        dict(
                            **use,
                            text=g["text"],
                            unit=u,
                            receipts=receipts,
                            receipt_hold=u in exceptions,
                            publish=False,
                        ),
                    )
                    continue
                for v in sorted(voices[lang]):
                    key = identity(lang, v, g["text"])
                    flags52 = []
                    if len(g["text"]) > 713 or len(g["text"]) * speeds[v] > 46:
                        flags52.append("duration")
                    if re.search(r"(?:[A-Z]\.\s*){2,}", g["text"]):
                        flags52.append("initials")
                    if "atomic_tokens" in g:
                        flags52.append("shared_block")
                    task = tasks.setdefault(
                        key,
                        {
                            "id": key,
                            "lang": lang,
                            "voice": v,
                            "text": g["text"],
                            "prior": prior.get(key),
                            "reference": v + "w" if v == "esESm12-v1" else v,
                            "requires": [
                                "verify_sentence",
                                "verify_receipts",
                                "protect_neighbors",
                                "complete_take",
                                "check_timing",
                                "listening",
                            ],
                            "allow_split": False,
                            "retry": "whole_only",
                            "flags": [],
                            "occurrences": [],
                        },
                    )
                    task["flags"] = sorted(set(task["flags"] + flags52))
                    task["occurrences"].append(use)
                    seen.add((key, loc, tuple(g["tokens"]), raw_sha, tuple(g["units"])))
            for r in flags:
                if r["next"] != "dependent":
                    continue
                i = int(r["char_offset"])
                affected = [g for g in groups if g["chars"][0] <= i <= g["chars"][1]]
                require(affected, "Missing dependency")
                reason = (
                    "boundary_check" if len(affected) > 1 else affected[0]["action"]
                )
                dependent[reason] += 1
                emit(
                    "dependencies",
                    {
                        "finding": int(r["finding"]),
                        "location": loc,
                        "action": reason,
                        "groups": [g["tokens"] for g in affected],
                    },
                )
            emit(
                "overlay",
                {
                    "location": loc,
                    "source_sha": raw_sha,
                    "scope": scope,
                    "original_edges": sents,
                    "edits": p["edits"],
                    "merged": p["merged"],
                    "findings": p["findings"],
                    "words": p["words"],
                    "groups": groups,
                    "publish": False,
                },
            )
        require(
            not wanted and sum(dependent.values()) == 872,
            "Missing locations or dependencies",
        )
        conflicts = set()
        for key, q in queue.items():
            if not q["selected"]:
                continue
            for x in q["occurrences"]:
                loc = tuple(x["location"])
                if (
                    (key, loc, tuple(x["tokens"]), x["source_sha"], tuple(x["units"]))
                    not in seen
                    or loc in edges
                    or holds.get(loc)
                ):
                    conflicts.add(key)
                    emit(
                        "queue_conflicts",
                        {"id": key, "location": loc, "state": q["state"]},
                    )
        for key, task in sorted(tasks.items()):
            q = queue.get(key)
            if key in conflicts:
                status = "conflict"
            elif q:
                status = "sentence_" + q["state"]
            elif task["prior"]:
                status = "prior_unqueued"
            else:
                status = "new_review"
            queue_states[status] += 1
            emit(
                "inventory",
                dict(
                    **task,
                    status=status,
                    sentence_job=q and q["job"],
                    master=q and q["master"],
                    publish=False,
                ),
            )
        prior_missing = set(prior) - set(tasks)
        for key in sorted(prior_missing):
            emit(
                "prior_recheck",
                {
                    "id": key,
                    "lane": prior[key],
                    "selected": key in queue and queue[key]["selected"],
                    "publish": False,
                },
            )
    report = {
        "run": RUN,
        "source_snapshot": stamp,
        "sentence_snapshot": stamp2,
        "planner": digest(Path(__file__).read_bytes()),
        "inputs": PINS52,
        "paragraphs": counts,
        "groups": actions,
        "dependencies": dependent,
        "receipt_checks": accepted,
        "selected": sum(q["selected"] for q in queue.values()),
        "conflicts": len(conflicts),
        "inventory": queue_states,
        "prior_recheck": len(prior_missing),
        "hashes": {p.name: digest(p.read_bytes()) for p in out.glob("*.jsonl")},
    }
    (out / "manifest.json").write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    dest = parser.parse_args().destination.resolve()
    if dest.exists():
        parser.error("Use a fresh folder")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "snapshot"
        folder.mkdir()
        inventory(default, folder)
        folder.rename(dest)
