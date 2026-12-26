"""Build a private, resumable one-take queue. No cloud or controller calls."""

import argparse
import csv
import fcntl
import json
import os
import re
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

from prepare import default, digest, pilot, schema
from repair_first import RUN

# A second sentence queue, such as the split-sentence run, sets its own folder.
FOLDER = Path(
    os.environ.get("BABELING_SENTENCE_FOLDER") or default.parent / "audio-sentence-24"
).resolve()
SCOPE = "sentence-v1"
IMAGE = (Path(__file__).parent / "fleet-image.txt").read_text().strip()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identity(lang, voice, text):
    return digest(
        json.dumps(
            [RUN, lang, voice, text], ensure_ascii=False, separators=(",", ":")
        ).encode()
    )


def pace():
    totals = {}
    with (default / "phase-a4/results.csv").open() as f:
        for r in csv.DictReader(f):
            chars, seconds = totals.get(r["voice"], (0, 0))
            totals[r["voice"]] = chars + int(r["chars"]), seconds + float(r["raw"])
    return {v: sec / n for v, (n, sec) in totals.items()}


def hold(r, speeds, explicit):
    if r["lane"] != "first_batch" and not (explicit and r["lane"] == "shared_block"):
        return r["lane"]
    if set(r["flags"]) - ({"shared_block"} if explicit else set()):
        return "unresolved"
    if re.search(r"(?:[A-Z]\.\s*){2,}", r["text"]):
        return "initials"
    if (
        r["characters"] > 713
        or max(r["estimated_seconds"], r["characters"] * speeds[r["voice"]]) > 46
    ):
        return "duration"
    return None


def validate(r):
    v, t = r["voice"], r["text"]
    require(
        r["id"] == identity(r["lang"], v, t)
        and len(t) == r["characters"]
        and t.strip(),
        "Invalid sentence identity",
    )
    require(
        r["allow_split"] is False
        and r["retry"] == "whole_only"
        and r["status"] == "offline_only",
        "Unsafe retry policy",
    )
    require(r["reference"] == (v + "w" if v == "esESm12-v1" else v), "Wrong reference")
    require(
        r["occurrences"]
        and all(
            len(x["units"]) >= 2 and x["location"][2] == r["lang"]
            for x in r["occurrences"]
        ),
        "Invalid split mapping",
    )


def selection(plan, ids):
    meta = json.loads((plan / "manifest.json").read_text())
    data = (plan / "regeneration.jsonl").read_bytes()
    require(
        meta["run"] == RUN and digest(data) == meta["hashes"]["regeneration.jsonl"],
        "Wrong run or modified A.3 plan",
    )
    requested = (
        None
        if ids is None
        else {s.strip() for s in ids.read_text().splitlines() if s.strip()}
    )
    speeds = pace()
    selected = {}
    counts = Counter()
    seen = set()
    for line in data.splitlines():
        r = json.loads(line)
        key = r["id"]
        require(key not in seen, "Duplicate candidate")
        seen.add(key)
        if requested is not None and key not in requested:
            continue
        validate(r)
        reason = hold(r, speeds, requested is not None)
        if reason:
            require(requested is None, f"Requested {key} is on hold ({reason})")
            counts[reason] += 1
        else:
            selected[key] = line.decode()
    require(requested is None or requested == set(selected), "Unknown selection ID")
    require(selected, "Empty selection")
    return selected, counts


def release():
    raw = (default / "published.json").read_bytes()
    voices = json.loads((pilot / "manifest.json").read_text())["voices"]
    refs = json.loads((pilot / "optimize/abc/private/input").read_text())["refs"]
    require(
        digest(json.dumps([json.loads(raw), voices, refs], sort_keys=True).encode())
        == RUN,
        "Release or voice drift",
    )
    require("esESm12-v1w" in refs, "Missing short reference")
    return raw


@contextmanager
def exclusive(folder):
    with (folder / "controller.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def idle(db):
    require(
        not db.execute("select 1 from charges where stop is null").fetchone(),
        "Reconcile open Salad groups first",
    )


def readonly(folder):
    return sqlite3.connect(
        (folder / "queue.db").resolve().as_uri() + "?mode=ro", uri=True
    )


def initialize(db):
    schema(db)
    db.executescript("""
    create table sentences(job integer primary key, candidate text unique not null, record text not null, selected integer not null);
    create table takes(job integer primary key, seed integer, attempt integer, reference text, batch text, sha text);
    """)
    db.executemany(
        "insert into meta values(?,?)",
        [("signature", RUN), ("scope", SCOPE), ("image", IMAGE), ("budget", "5")],
    )


def check(db):
    meta = dict(db.execute("select key,value from meta"))
    require(
        meta.get("scope") == SCOPE
        and meta.get("signature") == RUN
        and meta.get("image") == IMAGE,
        "Wrong queue or image",
    )
    require(
        not db.execute("""select 1 from jobs j left join sentences s on j.id=s.job left join units u on u.id=j.unit
      where s.job is null or u.id is null or j.kind!='passage' or u.kind!='passage'
      or (j.state in ('pending','leased') and s.selected!=1)""").fetchone(),
        "Unexpected job",
    )
    speeds = pace()
    records = []
    for (
        key,
        line,
        lang,
        v,
        t,
        size,
    ) in db.execute("""select s.candidate,s.record,u.lang,j.voice,u.text,j.size from sentences s
        join jobs j on s.job=j.id join units u on j.unit=u.id where s.selected=1 order by s.candidate"""):
        r = json.loads(line)
        validate(r)
        require(
            (key, lang, v, t, size)
            == tuple(r[k] for k in ("id", "lang", "voice", "text", "characters"))
            and not hold(r, speeds, True),
            "Queue drift",
        )
        records.append(line)
    require(
        records and digest("\n".join(records).encode()) == meta.get("selection"),
        "Selection mismatch",
    )


def stage(db, selected):
    idle(db)
    require(
        not db.execute("select 1 from leases").fetchone(),
        "Resume interrupted queue before replacing selection",
    )
    db.execute("update sentences set selected=0")
    db.execute("update jobs set state='excluded' where state='pending'")
    for key, line in selected.items():
        r = json.loads(line)
        row = db.execute(
            "select job from sentences where candidate=?", (key,)
        ).fetchone()
        if row:
            db.execute(
                "update sentences set selected=1,record=? where job=?", (line, row[0])
            )
            db.execute(
                "update jobs set state='pending' where id=? and state='excluded'",
                (row[0],),
            )
            continue
        args = (r["lang"], r["text"])
        db.execute(
            "insert or ignore into units(lang,kind,text) values(?,'passage',?)", args
        )
        unit = db.execute(
            "select id from units where lang=? and kind='passage' and text=?", args
        ).fetchone()[0]
        job = db.execute(
            "insert into jobs(unit,voice,kind,size) values(?,?,'passage',?)",
            (unit, r["voice"], len(r["text"])),
        ).lastrowid
        db.execute("insert into sentences values(?,?,?,1)", (job, key, line))
    fingerprint = digest("\n".join(selected[k] for k in sorted(selected)).encode())
    db.execute("insert or replace into meta values('selection',?)", (fingerprint,))
    check(db)


def prepare(plan, ids):
    selected, counts = selection(plan, ids)
    raw = release()
    FOLDER.mkdir(mode=0o700, exist_ok=True)
    require(not FOLDER.is_symlink(), "Unsafe queue path")
    with exclusive(FOLDER):
        path = FOLDER / "queue.db"
        new = not path.exists()
        if new:
            (FOLDER / "published.json").write_bytes(raw)
            (FOLDER / "masters").mkdir(mode=0o700, exist_ok=True)
        require((FOLDER / "published.json").read_bytes() == raw, "Publication drift")
        with tempfile.TemporaryDirectory(dir=FOLDER) as tmp:
            dest = Path(tmp) / "queue.db" if new else path
            with closing(sqlite3.connect(dest)) as db, db:
                if new:
                    initialize(db)
                else:
                    check(db)
                stage(db, selected)
            if new:
                dest.rename(path)
    print("Selected", len(selected), "Held", dict(counts))


def inspect(ready):
    with closing(readonly(FOLDER)) as db:
        check(db)
        print(
            "Selected jobs",
            db.execute("""select state,count(*),sum(size) from jobs join sentences on job=id
          where selected=1 group by state""").fetchall(),
        )
        if ready:
            idle(db)
            require(not (FOLDER / "STOP").exists(), "STOP present")
            require(
                db.execute(
                    "select 1 from jobs where state in ('pending','leased')"
                ).fetchone(),
                "Nothing pending",
            )



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "show", "ready"])
    parser.add_argument("--plan", type=Path, default=default / "phase-a3")
    parser.add_argument("--ids", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            prepare(args.plan, args.ids)
        inspect(args.action == "ready")
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
