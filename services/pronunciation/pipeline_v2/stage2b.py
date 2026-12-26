"""Create a resumable local candidate ledger. No worker or cloud connection."""

import hashlib
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from prepare import here, root

from .clauses import plan
from .limits import route
from .reuse import approved, key, lookup, profiles, resolve

OUT = root / "outputs/pronunciation-v2/stage2b"
STORE = OUT.parent / "masters"

SCHEMA = """
CREATE TABLE meta(name TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE request(
 id INTEGER PRIMARY KEY,lookup TEXT UNIQUE NOT NULL,lang TEXT,voice TEXT,kind TEXT,
 prompt TEXT,target TEXT,alternate TEXT,state TEXT,master TEXT,attempt INTEGER DEFAULT 0);
CREATE TABLE occurrence(location TEXT,lo INTEGER,hi INTEGER,request INTEGER REFERENCES request);
CREATE TABLE ar_plan(location TEXT,lo INTEGER,hi INTEGER,status TEXT,parts INTEGER,spoken TEXT);
CREATE TABLE ar_piece(location TEXT,parent_lo INTEGER,parent_hi INTEGER,ordinal INTEGER,lo INTEGER,hi INTEGER,
 request INTEGER REFERENCES request,pause_ms INTEGER);
CREATE TABLE attempt(request INTEGER REFERENCES request,number INTEGER,lease TEXT UNIQUE,
 dispatch TEXT,reason TEXT,master TEXT,metrics TEXT,PRIMARY KEY(request,number));
"""


def populate(
    db,
    path,
    info,
    profiles_by_voice,
    choices,
    store,
    *,
    arabic_planner=plan,
    passage_gate=None,
    groups=None,
):
    lang = path.parent.name
    sha = hashlib.sha256()
    ids = {}
    with (path / "plan.jsonl").open("rb") as lines:
        for line in lines:
            sha.update(line)
            r = json.loads(line)
            if r["holds"]:
                continue
            links = []
            for kind, units in [("word", r["words"]), ("passage", r["narration"])]:
                planned = []
                for original in units:
                    if kind == "passage" and "group_id" in original:
                        group = groups[original["group_id"]]
                        if lang == "ar":
                            db.execute(
                                "insert into ar_plan values(?,?,?,?,?,?)",
                                (
                                    r["location"],
                                    *original["span"],
                                    "grouped",
                                    len(original["pieces"]),
                                    original["spoken"],
                                ),
                            )
                        for ref in original["pieces"]:
                            piece = group["pieces"][ref["ordinal"]]
                            planned.append(
                                (
                                    piece | {"span": ref["span"]},
                                    ref["ordinal"],
                                    original["span"] if lang == "ar" else None,
                                )
                            )
                    elif kind == "passage" and lang == "ar":
                        pieces, status = arabic_planner(r, original)
                        db.execute(
                            "insert into ar_plan values(?,?,?,?,?,?)",
                            (
                                r["location"],
                                *original["span"],
                                status,
                                len(pieces),
                                original["spoken"],
                            ),
                        )
                        planned.extend(
                            (piece, n, original["span"])
                            for n, piece in enumerate(pieces)
                        )
                    else:
                        planned.append((original, None, None))
                for u, n, parent in planned:
                    if u["holds"] or not u["spoken"]:
                        continue
                    if (
                        lang != "ar"
                        and kind == "passage"
                        and (
                            not passage_gate(lang, u)
                            if passage_gate
                            else any(
                                route(lang, v, r, u)[0] != "baseline"
                                for v in profiles_by_voice
                            )
                        )
                    ):
                        continue
                    for voice, profile in profiles_by_voice.items():
                        k = lookup(lang, voice, profile, kind, u)
                        if k not in ids:
                            master = resolve(choices, store, k, lang, voice, kind)
                            ids[k] = db.execute(
                                """INSERT INTO request(lookup,lang,voice,kind,prompt,target,alternate,state,master)
                            VALUES(?,?,?,?,?,?,?,?,?)""",
                                (
                                    k,
                                    lang,
                                    voice,
                                    kind,
                                    u["spoken"],
                                    u.get("target"),
                                    u.get("alternate"),
                                    "reuse" if master else "candidate",
                                    master,
                                ),
                            ).lastrowid
                        if parent is not None:
                            db.execute(
                                "insert into ar_piece values(?,?,?,?,?,?,?,?)",
                                (
                                    r["location"],
                                    *parent,
                                    n,
                                    *u["span"],
                                    ids[k],
                                    u["pause"],
                                ),
                            )
                        links.append((r["location"], *u["span"], ids[k]))
            db.executemany("INSERT INTO occurrence VALUES(?,?,?,?)", links)
    if sha.hexdigest() != info["plan_sha"]:
        raise ValueError("Plan drift")


def build(stage):
    raw = (stage / "summary.json").read_bytes()
    info = json.loads(raw)
    if (
        hashlib.sha256(raw).hexdigest() != stage.name
        or info["stage"] != "2A"
        or info["launchable"] is not False
    ):
        raise ValueError("Invalid stage 2A input")
    for name, expected in info["policy"].items():
        if hashlib.sha256((here / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Rebuild 2A after policy change")
    choices = approved()
    voices = {lang: profiles(lang) for lang in info["languages"]}
    policy = [
        hashlib.sha256((Path(__file__).parent / p).read_bytes()).hexdigest()
        for p in (
            "reuse.py",
            "stage2b.py",
            "attempts.py",
            "clauses.py",
            "arabic_pauses.json",
        )
    ]
    batch = key(stage.name, voices, sorted(choices.items()), policy)
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / batch
    if dest.exists():
        with closing(
            sqlite3.connect((dest / "ledger.db").as_uri() + "?mode=ro", uri=True)
        ) as db:
            if (
                json.loads(
                    db.execute(
                        "select value from meta where name='manifest'"
                    ).fetchone()[0]
                )["batch"]
                != batch
            ):
                raise ValueError("Ledger identity mismatch")
            for k, l, v, t, sha in db.execute(
                "select lookup,lang,voice,kind,master from request where state='reuse'"
            ):
                if resolve(choices, STORE, k, l, v, t) != sha:
                    raise ValueError("Approval changed")
        print(dest)
        return dest
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        folder = Path(tmp) / "batch"
        folder.mkdir()
        summary = {
            "stage": "2B",
            "input": stage.name,
            "launchable": False,
            "profiles": voices,
            "catalog_complete": {
                l: d["catalog_complete"] for l, d in info["languages"].items()
            },
            "batch": batch,
            "policy": policy,
        }
        with closing(sqlite3.connect(folder / "ledger.db")) as db, db:
            db.execute("pragma foreign_keys=on")
            db.execute("pragma cache_size=-180000")
            db.executescript(SCHEMA)
            db.execute("insert into meta values('manifest',?)", (json.dumps(summary),))
            for lang, d in info["languages"].items():
                path = stage.parents[1] / "stage1" / lang / d["snapshot"]
                data = (path / "summary.json").read_bytes()
                if hashlib.sha256(data).hexdigest() != path.name or set(
                    voices[lang]
                ) != set(d["voices"]):
                    raise ValueError("Snapshot or narrator mismatch")
                populate(db, path, json.loads(data), voices[lang], choices, STORE)
            db.execute("create index links on occurrence(request)")
            db.execute(
                "create index arabic_parts on ar_piece(location,parent_lo,parent_hi,ordinal)"
            )
            summary["arabic_narration"] = dict(
                db.execute("select status,count(*) from ar_plan group by status")
            )
            with (folder / "arabic-review.jsonl").open("w") as review:
                for loc, lo, hi, status, text in db.execute(
                    "select location,lo,hi,status,spoken from ar_plan where status in ('needs_linguistic_review','punctuation_mismatch')"
                ):
                    print(
                        json.dumps(
                            {
                                "location": loc,
                                "span": [lo, hi],
                                "reason": status,
                                "spoken": text,
                            },
                            ensure_ascii=False,
                        ),
                        file=review,
                    )
            summary["counts"] = [
                {"lang": l, "kind": k, "state": s, "requests": n, "occurrences": o}
                for l, k, s, n, o in db.execute("""select lang,kind,state,count(*),sum(n) from request join
               (select request,count(*) n from occurrence group by request) on request.id=request
               group by lang,kind,state order by lang,kind,state""")
            ]
        (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        folder.rename(dest)
    print(dest, flush=True)
    return dest
