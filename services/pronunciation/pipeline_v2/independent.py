"""Stage 4I reader-sourced request ledger and bounded independent PC dispatch."""

import argparse
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from prepare import here

from . import spoken_overrides
from .reader_sentences import (
    bind_words,
    local_readings,
    reader_units,
    sentence,
)
from .reuse import key, lookup, profiles
from .stage2b import SCHEMA
from .stage4 import sha
from .stage4g import verify

LIMITS = {"ja": 288, "ko": 321, "pt": 1499}
TABLES = """
CREATE TABLE sentence(lang TEXT, location TEXT, text TEXT, mode TEXT, probe INTEGER, binding TEXT,
 PRIMARY KEY(lang,location));
CREATE TABLE member(lang TEXT,location TEXT,ordinal INTEGER,request INTEGER REFERENCES request,
 pause_ms INTEGER, PRIMARY KEY(lang,location,request,ordinal),
 FOREIGN KEY(lang,location) REFERENCES sentence);
CREATE INDEX member_request ON member(request);
CREATE TABLE word(lang TEXT,location TEXT,lo INTEGER,hi INTEGER,binding TEXT,reason TEXT,
 PRIMARY KEY(lang,location,lo,hi), FOREIGN KEY(lang,location) REFERENCES sentence);
"""


def policy():
    return {
        name: sha((here / name).read_bytes())
        for name in (
            "worker.py",
            "silma_worker.py",
            "arabic_policy.py",
            "fleet.py",
            "pipeline_v2/independent.py",
            "pipeline_v2/sentence_render.py",
            "pipeline_v2/reader_sentences.py",
            "pipeline_v2/limits.py",
            "pipeline_v2/attempts.py",
            "pipeline_v2/pt_worker.py",
            "pipeline_v2/reuse.py",
            "pipeline_v2/rehearse.py",
            "pipeline_v2/boundaries.py",
            "pipeline_v2/boundaries.json",
            "pipeline_v2/clauses.py",
            "pipeline_v2/reconcile_catalog.py",
            "pipeline_v2/stage4h.py",
            "pipeline_v2/panes.py",
            "pipeline_v2/reuse_keys.py",
            "pipeline_v2/verified_sentences.json",
            "pipeline_v2/split_sentences.json",
            "pipeline_v2/spoken_overrides.py",
            "pipeline_v2/readings.csv",
        )
    }


def read_panes(path):
    index = {}
    if path:
        with path.open() as stream:
            for line in stream:
                page = json.loads(line)
                for loc, unit in reader_units(page):
                    k = (page["lang"], loc)
                    if k in index:
                        raise ValueError("Duplicate pane unit")
                    index[k] = unit | {
                        "edition": page["edition"],
                        "build": page["build"],
                        "held": loc in page.get("held", ()),
                    }
        if not index:
            raise ValueError("Empty pane export")
    return index


def populate(db, lang, voices, rows, readings, panes, used=None):
    ids = {}

    def request(kind, unit, voice, profile):
        token = lookup(lang, voice, profile, kind, unit)
        if token not in ids:
            ids[token] = db.execute(
                "insert into request(lookup,lang,voice,kind,prompt,target,alternate,state) values(?,?,?,?,?,?,?,'candidate')",
                (
                    token,
                    lang,
                    voice,
                    kind,
                    unit["spoken"],
                    unit.get("target"),
                    unit.get("alternate"),
                ),
            ).lastrowid
        return ids[token]

    for row in rows:
        loc = row["location"]
        binding = unit = None
        if panes is not None:
            unit = panes.pop((lang, loc), None)
            if unit is None:
                continue
            # A held sentence stays queued but unbound, so it cannot render.
            if unit["held"]:
                unit = None
            elif unit["text"] != row["text"].rstrip():
                raise ValueError("Reader text drift " + loc)
            else:
                binding = {
                    k: unit[k]
                    for k in (
                        "unit_sha",
                        "pane_sha",
                        "lo",
                        "hi",
                        "text_sha",
                        "edition",
                        "build",
                    )
                }
        parts, mode = sentence(lang, row, readings)
        parts, words = spoken_overrides.apply(
            lang, loc, row["text"], parts, row["words"], set() if used is None else used
        )
        probe = (
            any(len(p["spoken"]) > LIMITS[lang] for p in parts)
            if lang in LIMITS
            else False
        )
        db.execute(
            "insert into sentence values(?,?,?,?,?,?)",
            (
                lang,
                loc,
                row["text"],
                mode,
                probe,
                json.dumps(binding) if binding else None,
            ),
        )
        if unit:
            found = bind_words(unit, [tuple(w["span"]) for w in row["words"]])
            for (a, b), (word, reason) in found.items():
                if word:
                    word |= {"edition": unit["edition"], "build": unit["build"]}
                db.execute(
                    "insert into word values(?,?,?,?,?,?)",
                    (lang, loc, a, b, json.dumps(word) if word else None, reason),
                )
        for voice, profile in voices.items():
            for n, p in enumerate(parts):
                i = request("passage", p, voice, profile)
                db.execute(
                    "insert into member values(?,?,?,?,?)",
                    (lang, loc, n, i, p.get("pause", 0)),
                )
                db.execute(
                    "insert into occurrence values(?,?,?,?)", (loc, *p["span"], i)
                )
            for w in words:
                if not w["holds"] and w["spoken"]:
                    i = request("word", w, voice, profile)
                    db.execute(
                        "insert into occurrence values(?,?,?,?)", (loc, *w["span"], i)
                    )


def build(base, pane_path=None):
    verify(base)
    meta = json.loads((base / "summary.json").read_text())
    if meta["stage"] != "4H" or meta["batch"] != base.name or meta["launchable"]:
        raise ValueError("Expected private 4H")
    panes = read_panes(pane_path) if pane_path else None
    info = {
        "stage": "4I",
        "parent": base.name,
        "launchable": False,
        "policy": policy(),
        "profiles": meta["profiles"],
        "panes": sha(pane_path.read_bytes()) if pane_path else None,
    }
    dest = base.parents[1] / "stage4i" / key(info)
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "queue"
        folder.mkdir()
        with closing(sqlite3.connect(folder / "queue.db")) as db, db:
            db.executescript(
                "pragma foreign_keys=on; pragma cache_size=-180000;" + SCHEMA + TABLES
            )
            used = set()
            for lang, voices in info["profiles"].items():
                if json.loads(json.dumps(profiles(lang))) != voices:
                    raise ValueError("Narrator drift")
                local = local_readings(base, meta, lang)
                with (base / lang / "catalog/plan.jsonl").open() as f:
                    populate(db, lang, voices, map(json.loads, f), local, panes, used)
            unused = {k for k in spoken_overrides.table() if k[0] in info["profiles"]} - used
            if unused:
                raise ValueError(f"{len(unused)} readings unused, e.g. {sorted(unused)[:3]}")
            if panes:
                raise ValueError(f"Unprepared reader sentence {next(iter(panes))}")
            db.execute("create index by_request on occurrence(request)")
            db.execute("insert into meta values('manifest',?)", (json.dumps(info),))
            summary = db.execute(
                "select lang,mode,probe,count(*) from sentence group by 1,2,3"
            ).fetchall()
            if db.execute("pragma foreign_key_check").fetchone():
                raise ValueError("Broken references")
        (folder / "summary.json").write_text(
            json.dumps(info | {"counts": summary}, indent=2)
        )
        folder.rename(dest)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["build", "render"])
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--panes", type=Path)
    parser.add_argument("--lang")
    parser.add_argument("--location")
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    if args.action == "build":
        print(build(args.snapshot.resolve(), args.panes))
    else:
        from .sentence_render import render

        render(args.snapshot.resolve(), args.lang, args.location, args.probe)
