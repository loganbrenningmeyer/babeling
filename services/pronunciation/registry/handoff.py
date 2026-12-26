"""Build a private, read-only reconciliation of Audio First sources in a fresh directory."""

import argparse
import csv
import json
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import catalog
import quarantine

from sentence_queue import FOLDER, RUN, SCOPE, identity, readonly, require, validate  # isort: skip

FIRST = catalog.default
AUDIT = FIRST / "phase-a5-5"
REGISTRY = FIRST.parent / "audio-registry"


def lines(path):
    with path.open() as f:
        yield from map(json.loads, f)


def keyed(path):
    result = {}
    for row in lines(path):
        require(row["id"] not in result, "Duplicate requirement")
        result[row["id"]] = row
    return result


def span(r):
    return tuple(r["location"]), tuple(r["tokens"]), r["source_sha"], tuple(r["units"])


def sentences(out, ledger):
    completed = keyed(AUDIT / "completed.jsonl")
    planned = keyed(AUDIT / "plan.jsonl")
    required = keyed(AUDIT / "reconciled/requirements.jsonl")
    require(not planned.keys() & completed.keys(), "Completed take in plan")
    counts = Counter()
    with closing(readonly(FOLDER)) as db, (out / "sentences.jsonl").open("w") as f:
        db.execute("begin")
        meta = dict(
            db.execute(
                "select key,value from meta where key in ('scope','signature','image','selection','store')"
            )
        )
        require((meta["scope"], meta["signature"]) == (SCOPE, RUN), "Wrong campaign")
        for j, k, record, h, size, v, l, t, seed, attempt, ref, sha in db.execute("""
            select j.id,s.candidate,s.record,j.sha,j.bytes,j.voice,u.lang,u.text,
                a.seed,a.attempt,a.reference,a.sha from jobs j join sentences s on s.job=j.id
                join units u on j.unit=u.id join takes a on a.job=j.id
                where j.state='accepted' order by j.id"""):
            row = json.loads(record)
            validate(row)
            done = completed.pop(k)
            target = required[k]
            require(
                k == row["id"] == identity(l, v, t)
                and j == done["job"] == target["sentence_job"]
                and h == done["master"] == target["master"] == sha
                and ref == target["reference"] == row["reference"],
                "Receipt drift",
            )
            require(
                Counter(map(span, row["occurrences"]))
                == Counter(map(span, target["occurrences"])),
                "Mapping drift",
            )
            path = Path(meta["store"]) / h[:2] / h[2:4] / (h + ".flac")
            require(
                path.stat().st_size == size and catalog.digest(path.read_bytes()) == h,
                "Missing or changed FLAC",
            )
            counts["masters"] += 1
            counts["occurrences"] += len(target["occurrences"])
            counts["in_pilot"] += h in ledger
            counts["longer_than_30s"] += done["seconds"] > 30
            print(
                json.dumps(
                    {
                        **done,
                        "kind": "sentence",
                        "scope": SCOPE,
                        "signature": RUN,
                        "image": meta["image"],
                        "selection": meta["selection"],
                        "lang": l,
                        "text": t,
                        "reference": ref,
                        "seed": seed,
                        "attempt": attempt,
                        "occurrences": target["occurrences"],
                        "publish": False,
                    },
                    ensure_ascii=False,
                ),
                file=f,
            )
        require(
            not completed
            and counts["masters"]
            == db.execute("select count(*) from jobs").fetchone()[0],
            "Campaign changed",
        )
    return counts, Counter(t["lane"] for t in planned.values())


def reconcile(out):
    with closing(
        sqlite3.connect((REGISTRY / "ledger.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        ledger = dict(
            db.execute("select job,master from take where live=1 and run=?", (RUN,))
        )
    result = {"as_of": datetime.now(UTC).isoformat(), "pilot_live": len(ledger)}
    result["sentence"], result["lanes"] = sentences(out, set(ledger.values()))
    with closing(readonly(FIRST)) as db:
        db.execute("begin")
        states = dict(db.execute("select id,state from jobs"))
        result["source"] = Counter(states.values())
        result["remaining"] = Counter(
            states[int(r["job"])]
            for r in csv.DictReader((AUDIT / "remaining.csv").open())
        )
        with (catalog.HERE / "quarantine.csv").open() as f:
            decisions = list(csv.DictReader(f))
        require(
            len({int(r["job"]) for r in decisions}) == len(decisions),
            "Duplicate decision",
        )
        with (REGISTRY / "quarantine-review.csv").open() as f:
            current = Counter(tuple(r) for r in list(csv.reader(f))[1:])
        actual = Counter(tuple(map(str, row)) for row in quarantine.worklist(db))
        require(actual == current, "Regenerate stale quarantine worklist")
        require(
            {r[0] for r in actual} == {r["job"] for r in decisions}
            and not any(r[6] == "unclassified" for r in actual),
            "Decision drift",
        )
        result["quarantine"] = Counter(r["action"] for r in decisions)
        result["unmapped"] = sum(r[-1] == "UNMAPPED" for r in actual)
        result["contexts"] = sum(actual.values())
        targets = []
        for r in decisions:
            if r["action"] not in ("recover", "number"):
                continue
            t = r["reading"] or r["text"]
            candidates = list(
                db.execute(
                    """select u.text,j.id,j.sha from units u join jobs j on j.unit=u.id
                where u.lang=? and u.kind='word' and u.text in (?,?,?) and j.voice=? and j.state='accepted'""",
                    (
                        r["lang"],
                        t,
                        t.capitalize(),
                        t.upper() if r["action"] == "number" else t.lower(),
                        r["voice"],
                    ),
                )
            )
            targets.append({**r, "candidates": candidates, "approved": False})
        result["possible_reuse"] = Counter(
            r["action"] for r in targets if r["candidates"]
        )
        (out / "reuse.json").write_text(
            json.dumps(targets, indent=2, ensure_ascii=False)
        )
        gaps = list(lines(FIRST / "status-reconciliation/word_gaps.jsonl"))
        result["word_gaps"] = sum(
            not db.execute(
                "select 1 from units where lang=? and kind='word' and text=?",
                (r["lang"], r["text"]),
            ).fetchone()
            for r in gaps
        )
        result["quarantine_gap_overlap"] = len(
            {(r["lang"], r["text"]) for r in gaps}
            & {(r["lang"], r["text"]) for r in decisions}
        )
    files = [
        catalog.HERE / "quarantine.csv",
        REGISTRY / "quarantine-review.csv",
        FIRST / "status-reconciliation/word_gaps.jsonl",
        FIRST / "phase-a5-2/overlay.jsonl",
        FIRST / "phase-a5-2/holds.jsonl",
        *[
            AUDIT / n
            for n in (
                "approved.jsonl",
                "plan.jsonl",
                "source-repairs.jsonl",
                "blocks.jsonl",
                "reconciled/decisions.jsonl",
                "reconciled/requirements.jsonl",
                "completed.jsonl",
                "remaining.csv",
            )
        ],
    ]
    result["inputs"] = {
        str(p.relative_to(catalog.ROOT)): catalog.digest(p.read_bytes()) for p in files
    }
    result["outputs"] = {p.name: catalog.digest(p.read_bytes()) for p in out.iterdir()}
    (out / "manifest.json").write_text(json.dumps(result, indent=2))
    print(
        json.dumps({k: v for k, v in result.items() if k not in ("inputs", "outputs")})
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    dest = p.parse_args().destination.resolve()
    if dest.exists():
        p.error("Use a fresh destination")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "handoff"
        stage.mkdir()
        reconcile(stage)
        stage.rename(dest)
