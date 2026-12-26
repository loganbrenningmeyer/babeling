"""Build the offline group ledger from an immutable Stage 4F catalog."""

import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from .boundaries import resolve_pairs
from .reconcile_catalog import arabic_plan, eligible
from .reuse import approved, key, lookup
from .stage2b import SCHEMA, STORE, populate
from .stage4 import sha, validate

TABLES = """
CREATE TABLE playback_group(id TEXT PRIMARY KEY,lang TEXT,mode TEXT,text TEXT);
CREATE TABLE playback_member(group_id TEXT REFERENCES playback_group,member INTEGER,location TEXT,lo INTEGER,hi INTEGER,group_lo INTEGER,group_hi INTEGER,PRIMARY KEY(group_id,member));
CREATE INDEX playback_rows ON playback_member(location);
CREATE TABLE playback_take(group_id TEXT REFERENCES playback_group,ordinal INTEGER,voice TEXT,request INTEGER REFERENCES request,group_lo INTEGER,group_hi INTEGER,pause_ms INTEGER,PRIMARY KEY(group_id,ordinal,voice));
"""


def process(src, dest, lang, info, rules):
    wanted = {k for e in rules for k in e["locations"]}
    data = src / "plan.jsonl"
    before = hashlib.sha256()
    rows = {}
    idx = {}
    with data.open("rb") as stream:
        for i, line in enumerate(stream):
            before.update(line)
            r = json.loads(line)
            if r["location"] in wanted:
                idx[r["location"]] = i
                rows[r["location"]] = r
    if before.hexdigest() != info["plan_sha"]:
        raise ValueError("Input drift")
    for e in rules:
        a, b = e["locations"]
        if idx[b] != idx[a] + 1:
            raise ValueError("Nonadjacent pair")
    changed, groups = resolve_pairs(lang, rows, rules)
    dest.mkdir(parents=True)
    counts = Counter(info["counts"])
    flags = Counter()
    with (dest / "review.jsonl").open("w") as todo:
        for line in (src / "review.jsonl").read_text().splitlines():
            r = json.loads(line)
            if r["location"] in changed:
                continue
            flags.update(r["flags"])
            print(line, file=todo)
    shutil.copyfile(src / "changes.jsonl", dest / "changes.jsonl")
    after = hashlib.sha256()
    with (
        data.open("rb") as stream,
        (dest / "plan.jsonl").open("wb") as out,
        (dest / "changes.jsonl").open("a") as log,
    ):
        for line in stream:
            loc = json.loads(line)["location"]
            if loc in changed:
                r = changed[loc]
                validate(r)
                if rows[loc]["holds"]:
                    counts["word_units"] += len(r["words"])
                counts["passage_units"] += sum(len(p["pieces"]) for p in r["narration"])
                counts["held"] -= 1
                counts["planned"] += 1
                counts["narration_planned"] += 1
                counts["gained"] += 1
                print(json.dumps([loc, ["boundary_" + r["boundary_action"]]]), file=log)
                line = (
                    json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n"
                ).encode()
            after.update(line)
            out.write(line)
    info.update(counts=dict(counts), flags=dict(flags), plan_sha=after.hexdigest())
    info["actions"]["boundary_rows"] = len(changed)
    return groups


def map_groups(db, groups, profiles):
    for g in groups:
        gid = g["id"]
        lang = g["language"]
        db.execute(
            "insert into playback_group values(?,?,?,?)",
            (gid, lang, g["mode"], g["text"]),
        )
        for i, m in enumerate(g["members"]):
            db.execute(
                "insert into playback_member values(?,?,?,?,?,?,?)",
                (gid, i, m["location"], *m["span"], *m["group_span"]),
            )
        for j, p in enumerate(g["pieces"]):
            for v, profile in profiles[lang].items():
                token = lookup(lang, v, profile, "passage", p)
                (rid,) = db.execute(
                    "select id from request where lookup=?", (token,)
                ).fetchone()
                db.execute(
                    "insert into playback_take values(?,?,?,?,?,?,?)",
                    (gid, j, v, rid, *p["span"], p.get("pause", 0)),
                )
                for m in g["members"]:
                    a, b = m["group_span"]
                    x, y = p["span"]
                    if max(a, x) >= min(b, y):
                        continue
                    offset = m["span"][0] - a
                    if db.execute(
                        "select count(*) from occurrence where request=? and location=? and lo=? and hi=?",
                        (rid, m["location"], max(x, a) + offset, min(y, b) + offset),
                    ).fetchone() != (1,):
                        raise ValueError("Unmapped group member")


def build(base):
    result = json.loads((base / "summary.json").read_text())
    if result["stage"] != "4F" or result["launchable"] or result["batch"] != base.name:
        raise ValueError("Expected Stage 4F")
    here = Path(__file__).parent
    rules = json.loads((here / "boundaries.json").read_text())
    choices = approved()
    policy = {
        n: sha((here / n).read_bytes())
        for n in (
            "boundaries.json",
            "boundaries.py",
            "stage4g.py",
            "stage2b.py",
            "focused.py",
            "clauses.py",
            "limits.py",
            "reuse.py",
        )
    }
    dest = base.parents[1] / "stage4g" / key(result, policy, sorted(choices.items()))
    if dest.exists():
        verify(dest)
        print(dest)
        return dest
    dest.parent.mkdir(exist_ok=True, parents=True)
    result.update(stage="4G", parent=base.name, batch=dest.name, boundary_policy=policy)
    groups = []
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        folder = Path(temp) / "catalog"
        for lang, info in result["languages"].items():
            rel = Path(lang) / "catalog"
            groups.extend(
                process(
                    base / rel,
                    folder / rel,
                    lang,
                    info,
                    [e for e in rules if e["language"] == lang],
                )
            )
        write_ledger(base, folder, result, groups, choices)
        folder.rename(dest)
    print(dest)
    return dest


def write_ledger(base, folder, result, groups, choices, planner=arabic_plan):
    voices = result["profiles"]
    if (base / "editions").exists():
        shutil.copytree(base / "editions", folder / "editions")
    index = {g["id"]: g for g in groups}
    if len(index) != len(groups):
        raise ValueError("Duplicate group")
    raw = json.dumps(groups, ensure_ascii=False, indent=2).encode()
    (folder / "groups.json").write_bytes(raw)
    result["groups_sha"] = sha(raw)
    result["held_rows"] = sum(d["counts"]["held"] for d in result["languages"].values())
    result["freeze_ready"] = result["catalog_complete"] and not result["held_rows"]
    with closing(sqlite3.connect(folder / "ledger.db")) as db, db:
        db.executescript(SCHEMA + TABLES)
        db.execute("pragma foreign_keys=on")
        db.execute("pragma cache_size=-180000")
        for lang, info in result["languages"].items():
            populate(
                db,
                folder / lang / "catalog",
                info,
                voices[lang],
                choices,
                STORE,
                arabic_planner=planner,
                passage_gate=eligible,
                groups=index,
            )
            info["requests"] = dict(
                db.execute(
                    "select kind,count(*) from request where lang=? group by kind",
                    (lang,),
                )
            )
        db.execute("create index links on occurrence(request)")
        db.execute(
            "create index parents on ar_piece(location,parent_lo,parent_hi,ordinal)"
        )
        map_groups(db, groups, voices)
        db.execute("insert into meta values('manifest',?)", (json.dumps(result),))
    (folder / "summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2)
    )
    verify(folder)


def verify(folder):
    result = json.loads((folder / "summary.json").read_text())
    if sha((folder / "groups.json").read_bytes()) != result["groups_sha"]:
        raise ValueError("Group drift")
    for l, d in result["languages"].items():
        if sha((folder / l / "catalog/plan.jsonl").read_bytes()) != d["plan_sha"]:
            raise ValueError("Plan drift")
    with closing(
        sqlite3.connect((folder / "ledger.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        if (
            json.loads(
                db.execute("select value from meta where name='manifest'").fetchone()[0]
            )
            != result
            or db.execute("pragma foreign_key_check").fetchone()
        ):
            raise ValueError("Invalid ledger")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve())
