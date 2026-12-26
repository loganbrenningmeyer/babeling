"""Freeze the validated Wave 1 plan and verify it on a private copy of the queue."""

import csv
import json
import os
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sentence_queue as q
from sentence_queue import require

os.umask(0o077)
combined = sys.argv[1:] == ["--combined"]
src = q.default.parents[1] / "work/split-reconciliation" / ("combined" if combined else "second")
dest = src / ("campaign" if combined else "wave1")
require(not dest.exists(), "Wave 1 already exists. Preserve it before rebuilding.")
validation = json.loads((src / "validation.json").read_bytes())
require(
    q.digest((src.parent / "remaining.csv").read_bytes())
    == validation["remaining_sha"],
    "Audit drift",
)
raw = (src / ("combined.jsonl" if combined else "recommended.jsonl")).read_bytes()
records = {r["id"]: r for r in map(json.loads, raw.splitlines())}
require(len(records) == len(raw.splitlines()) == (6206 if combined else 474), "Unexpected selection size")
routes = {"paired", "standalone"}
if combined:
    routes.update(["neighbor_pending", "neighbor_listen", "neighbor_hold"])
with (src / "candidates.csv").open() as f:
    require(
        {r["id"] for r in csv.DictReader(f) if r["route"] in routes}
        == records.keys(),
        "Selection drift",
    )
audit = q.default / "phase-a5-5"


def index(name):
    with (audit / name).open() as f:
        return {r["id"]: r for r in map(json.loads, f) if r["id"] in records}


def spans(r):
    return Counter(
        (
            tuple(o["location"]),
            tuple(o["tokens"]),
            o["source_sha"],
            tuple(o["units"]),
            tuple(o.get("atomic_tokens") or []),
        )
        for o in r["occurrences"]
    )


require(not index("completed.jsonl"), "Already generated")
for filename in ["plan.jsonl", "reconciled/requirements.jsonl"]:
    inventory = index(filename)
    for k, r in records.items():
        source = inventory[k]
        require(
            all(
                r[x] == source[x]
                for x in ("lang", "text", "voice", "reference", "retry", "allow_split")
            )
            and spans(r) == spans(source),
            "Source drift " + k,
        )

published = q.release()
with tempfile.TemporaryDirectory(dir=src) as temp:
    folder = Path(temp)
    plan = folder / "plan"
    plan.mkdir()
    (plan / "regeneration.jsonl").write_bytes(raw)
    ids = plan / "ids.txt"
    ids.write_text("".join(k + "\n" for k in sorted(records)))
    manifest = {
        "run": q.RUN,
        "batch": validation["batch"],
        "image": q.IMAGE,
        "hashes": {
            "regeneration.jsonl": q.digest(raw),
            "ids.txt": q.digest(ids.read_bytes()),
        },
    }
    (plan / "manifest.json").write_text(json.dumps(manifest, indent=2))
    selected, held = q.selection(plan, ids)
    require(not held and selected.keys() == records.keys(), "Eligibility changed")
    copy = folder / "staged"
    copy.mkdir()
    (copy / "published.json").write_bytes(published)
    require(
        (q.FOLDER / "published.json").read_bytes() == published, "Publication drift"
    )
    with (
        q.exclusive(q.FOLDER),
        closing(q.readonly(q.FOLDER)) as live,
        closing(sqlite3.connect(copy / "queue.db")) as db,
    ):
        live.backup(db)
        q.check(db)
        pending_ids = {r[0] for r in db.execute(
            "select candidate from sentences join jobs on jobs.id=sentences.job where jobs.state='pending'"
        )}
        require(
            (combined or not pending_ids) and pending_ids <= records.keys()
            and not db.execute("select 1 from jobs where state not in ('accepted','pending')").fetchone()
            and not db.execute("select 1 from charges where stop is null").fetchone(),
            "Queue not idle",
        )

        def accepted(conn):
            return conn.execute(
                "select j.id,j.sha,t.sha,s.record from jobs j join takes t on t.job=j.id join sentences s on s.job=j.id where j.state='accepted' order by j.id"
            ).fetchall()

        previous = accepted(live)
        require(
            len(previous) == validation["accepted_preserved"], "Previous queue drift"
        )
        before = db.execute("select value from meta where key='selection'").fetchone()[
            0
        ]
        with db:
            q.stage(db, selected)
        require(
            db.execute("pragma integrity_check").fetchone() == ("ok",),
            "SQLite integrity",
        )
        require(previous == accepted(db) == accepted(live), "Prior receipt changed")
        pending = db.execute(
            """select j.id,s.candidate,j.voice,u.lang,u.text from jobs j join sentences s on s.job=j.id join units u on j.unit=u.id where j.state='pending' and s.selected=1 order by j.id"""
        ).fetchall()
        require(
            len(pending) == len(records) and {x[1] for x in pending} == records.keys(),
            "Wrong pending set",
        )
        require(
            live.execute("select value from meta where key='selection'").fetchone()[0]
            == before,
            "Live selection changed",
        )
        with (folder / "prompts.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "preview_job",
                    "candidate",
                    "voice",
                    "language",
                    "reference",
                    "lane",
                    "previous_audit",
                    "text",
                ]
            )
            for j, k, v, l, t in pending:
                r = records[k]
                require(
                    (v, l, t) == (r["voice"], r["lang"], r["text"])
                    and r["allow_split"] is False
                    and r["retry"] == "whole_only",
                    "Prompt mismatch",
                )
                writer.writerow(
                    [
                        j,
                        k,
                        v,
                        l,
                        r["reference"],
                        r["lane"],
                        inventory[k].get("status"),
                        t,
                    ]
                )
        receipt = dict(
            manifest,
            previous_selection=before,
            selection=db.execute(
                "select value from meta where key='selection'"
            ).fetchone()[0],
            pending=len(pending),
            characters=sum(len(x[4]) for x in pending),
            voices=Counter(x[2] for x in pending),
            lanes=Counter(r["lane"] for r in records.values()),
            accepted_preserved=len(previous),
            launched=False,
        )
        (folder / "receipt.json").write_text(json.dumps(receipt, indent=2))
    folder.rename(dest)
print(dest)
