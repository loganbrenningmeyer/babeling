"""Deterministic paired whole/automatic Arabic listening sample from a V2 ledger."""

import json
import random
import sqlite3
import sys
from pathlib import Path

import arabic

from .attempts import dispatch
from .clauses import seconds
from .rehearse import render_jobs
from .reuse import lookup, profiles
from .stage2b import OUT, SCHEMA


def run(folder, linguistic=False):
    meta = json.loads((folder / "summary.json").read_text())
    info = json.loads(
        (OUT.parent / "stage2a" / meta["input"] / "summary.json").read_text()
    )
    snap = info["languages"]["ar"]["snapshot"]
    source = sqlite3.connect(
        (folder / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True
    )
    home = (
        OUT.parent
        / ("linguistic-trials" if linguistic else "clause-trials")
        / folder.name
    )
    home.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(home / "trial.db")
    if not db.execute("select 1 from sqlite_master where name='request'").fetchone():
        db.executescript(SCHEMA)
    candidates = []
    plans = {
        (loc, a, b): n
        for loc, a, b, n in source.execute(
            "select location,lo,hi,parts from ar_plan where status=?",
            ("linguistic_clauses" if linguistic else "clauses",),
        )
    }
    with (OUT.parent / "stage1/ar" / snap / "plan.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            for u in r["narration"]:
                parent = (r["location"], *u["span"])
                if parent in plans:
                    candidates.append((parent, u, seconds(u["spoken"])))
    random.Random(735).shuffle(candidates)
    voices = profiles("ar")
    seen = set()
    samples = []
    for low, high, n in [(12, 15, 2), (15, 21, 2), (21, 28, 3)] * (
        1 if linguistic else 2
    ):
        options = [
            x
            for x in candidates
            if low < x[2] <= high and plans[x[0]] == n and x[0][0] not in seen
        ]
        parent, u, _d = min(options, key=lambda x: x[0][0].split(":")[0] in seen)
        seen.update([parent[0], parent[0].split(":")[0]])
        for voice, profile in voices.items():
            pieces = source.execute(
                """select lookup,prompt,pause_ms from ar_piece join request on request.id=ar_piece.request
    where location=? and parent_lo=? and parent_hi=? and voice=? order by ordinal""",
                (*parent, voice),
            ).fetchall()
            assert len(pieces) == n and "".join(
                "".join(p[1] for p in pieces).split()
            ) == "".join(u["spoken"].split())
            ids = []
            for k, t, _ in [
                (lookup("ar", voice, profile, "passage", u), u["spoken"], 0),
                *pieces,
            ]:
                db.execute(
                    "insert or ignore into request(lookup,lang,voice,kind,prompt,state) values(?,'ar',?,'passage',?,'candidate')",
                    (k, voice, t),
                )
                ids.append(
                    db.execute(
                        "select id from request where lookup=?", (k,)
                    ).fetchone()[0]
                )
            samples.append(
                {
                    "parent": parent,
                    "voice": voice,
                    "ids": ids,
                    "pauses": [p[2] for p in pieces],
                }
            )
    db.commit()
    (home / "samples.json").write_text(json.dumps(samples, indent=2))

    def next_job():
        row = db.execute(
            "select id from request where state in ('candidate','leased','retry') order by id limit 1"
        ).fetchone()
        return dispatch(db, row[0]) if row else {"stop": True}

    voice = next(iter(voices))
    warm = {
        "id": "control",
        "kind": "passage",
        "seed": 14713,
        "items": [[voice, "warm", voice, "سَأَفْعَلُ ذَلِكَ بِالتَّأْكِيدِ."]],
    }
    if not next_job().get("stop"):
        render_jobs(db, home, "ar", info, arabic.references(), warm, next_job)
    print(home)


if __name__ == "__main__":
    run(Path(sys.argv[1]), "--linguistic" in sys.argv[2:])
