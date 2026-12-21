"""Freeze visible reader text and token spans. No cloud writes."""

import base64
import csv
import gzip
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from itertools import groupby
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
pilot = root / "outputs/pronunciation-pilot"
base = Path.home() / "Documents/Babeling Catalog"
mirror = root / "work/story-release/mirror"
default = root / "outputs/audio-first"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def roster():
    with (root / "outputs/core-shelf/roster.csv").open(encoding="utf-8-sig") as f:
        return [x["ID"] for x in csv.DictReader(f) if x["Audio"] == "First"]


def fetch():
    code = base64.b64encode((here / "published.py").read_bytes()).decode()
    ids = roster()
    if len(ids) != 25 or not all(re.fullmatch("[a-z0-9-]+", b) for b in ids):
        raise ValueError("Review roster change")
    cmd = f"""python -c "import base64;exec(base64.b64decode('{code}'))" """ + " ".join(
        ids
    )
    raw = subprocess.check_output(["railway", "ssh", "-s", "babeling", cmd], cwd=root)
    data = json.loads(gzip.decompress(base64.b64decode(b"".join(raw.split()))))
    if set(data) != set(ids):
        raise ValueError("Missing or held title")
    return data


def verified(m):
    key = m["key"].replace("copies/2026-12-12-01/", "2026-12-12/")
    path = base / key
    if not path.exists():
        path = mirror / key
    raw = path.read_bytes()
    if digest(raw) != m["sha256"]:
        raise ValueError(path)
    return raw


def segments(p, idx):
    # Prefer whole sentences. Hard splits stay on token boundaries.
    start = idx[0]
    length = 0
    for sid, g in groupby(idx, key=p["sentIds"].__getitem__):
        group = list(g)
        size = sum(len(p["words"][j]) + len(p["spaces"][j]) for j in group)
        if length and size + length > 260:
            yield start, group[0]
            length = 0
            start = group[0]
        for j in group:
            n = len(p["words"][j]) + len(p["spaces"][j])
            if length and length + n > 260:
                yield start, j
                length = 0
                start = j
            length += n
    yield start, idx[-1] + 1


def schema(db):
    db.executescript("""
 CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
 CREATE TABLE units(id INTEGER PRIMARY KEY,lang TEXT,kind TEXT,text TEXT,UNIQUE(lang,kind,text));
 CREATE TABLE spans(book TEXT,page INTEGER,lang TEXT,lo INTEGER,hi INTEGER,sent TEXT,unit INTEGER);
 CREATE TABLE titles(book TEXT,unit INTEGER,PRIMARY KEY(book,unit)) WITHOUT ROWID;
 CREATE TABLE jobs(id INTEGER PRIMARY KEY,unit INTEGER,voice TEXT,kind TEXT,size INTEGER,
 state TEXT DEFAULT 'pending',attempt INTEGER DEFAULT 0,lease TEXT,reason TEXT,
 sha TEXT,bytes INTEGER,seconds REAL,UNIQUE(unit,voice));
 CREATE TABLE workers(id TEXT PRIMARY KEY,token TEXT,session TEXT,stage TEXT,seen REAL,started REAL,
 passrate REAL,wordrate REAL,probes TEXT DEFAULT '{}',slow INTEGER DEFAULT 0);
 CREATE TABLE leases(id TEXT PRIMARY KEY,worker TEXT,session TEXT,expires REAL,batch TEXT,metrics TEXT);
 CREATE TABLE charges(id TEXT PRIMARY KEY,start REAL,stop REAL,rate REAL);
 CREATE INDEX queue ON jobs(state,attempt,kind,size,id);
 CREATE INDEX leased ON jobs(lease) WHERE lease IS NOT NULL;
 """)


def build(folder, release):
    sys.path.insert(0, str(root / "services/api/src"))
    from api.services.catalog_spelling import pane_digest, project

    inp = json.loads((pilot / "optimize/abc/private/input").read_text())
    voices = json.loads((pilot / "manifest.json").read_text())["voices"]
    refs = inp["refs"]
    if len(voices) != 14 or any(x["id"] not in refs for x in voices):
        raise ValueError("Narrator mismatch")
    signature = digest(json.dumps([release, voices, refs], sort_keys=True).encode())
    dest = folder / "queue.db"
    if dest.exists():
        raise FileExistsError("Use a new run directory. Never overwrite receipts.")
    tmp = folder / "building.db"
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    schema(db)
    db.execute("insert into meta values('signature',?)", (signature,))
    for b, r in release.items():
        pages = json.loads(verified(r["pin"]))["pages"]
        ids = {}

        def unit(lang, kind, text):
            key = lang, kind, text
            if key not in ids:
                db.execute(
                    "insert or ignore into units(lang,kind,text) values(?,?,?)", key
                )
                ids[key] = db.execute(
                    "select id from units where lang=? and kind=? and text=?", key
                ).fetchone()[0]
            return ids[key]

        for n in sorted(map(int, pages)):
            if n in r["view"]["skip"]:
                continue
            pairs = json.loads(gzip.decompress(verified(pages[str(n)])))["alignments"]
            for lang in ("de", "en", "es", "fr", "it"):
                panes = [
                    (a, "src" if k.startswith(lang) else "tgt")
                    for k, a in pairs.items()
                    if lang in k.split("-") and a
                ]
                if not panes:
                    raise ValueError((b, n, lang, "missing"))
                a, side = panes[0]
                p = a[side]
                if any(pane_digest(x[s]) != pane_digest(p) for x, s in panes):
                    raise ValueError((b, n, lang, "pane mismatch"))
                if lang == r["lang"] and str(n) in r["edits"]:
                    check, edits = r["edits"][str(n)]
                    if pane_digest(p) != check:
                        raise ValueError("patch mismatch")
                    p = project(a, side, edits)[side]
                    if len(p.get("originalWords", {})) != len(edits):
                        raise ValueError("patch failed")
                par = p["parIds"]
                groups = [
                    list(g) for _, g in groupby(range(len(par)), key=par.__getitem__)
                ]
                expected, hidden = r["view"]["hide"].get(str(n), (len(groups), []))
                if len(groups) != expected:
                    raise ValueError((b, n, lang, "layout"))
                for i, idx in enumerate(groups):
                    if i in hidden:
                        continue
                    for lo, hi in segments(p, idx):
                        raw = "".join(
                            p["words"][j] + p["spaces"][j] for j in range(lo, hi)
                        ).strip()
                        if not raw:
                            continue
                        if len(raw) > 260:
                            raise ValueError((b, n, lang, "oversize token"))

                        def norm(t):
                            return t.replace(
                                "&",
                                dict(en="and", fr="et", it="e", es="y", de="und")[lang],
                            )

                        words = re.findall(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*|&", raw)
                        for w in words:
                            unit(lang, "word", norm(w))
                        if not words and not any(c.isdigit() for c in raw):
                            continue
                        uid = unit(lang, "passage", norm(raw))
                        db.execute(
                            "insert into spans values(?,?,?,?,?,?,?)",
                            (b, n, lang, lo, hi, json.dumps(p["sentIds"][lo:hi]), uid),
                        )
        db.executemany("insert into titles values(?,?)", ((b, v) for v in ids.values()))
        print(b, len(ids))
        db.commit()
    for v in voices:
        db.execute(
            """insert into jobs(unit,voice,kind,size) select id,?,kind,length(text) from units where lang=?""",
            (v["id"], v["code"]),
        )
    from spoken import exclude_artifacts
    exclude_artifacts(db)
    db.execute("create index mapping on titles(unit)")
    db.commit()
    print(
        db.execute("select kind,count(*),sum(size) from jobs group by kind").fetchall()
    )
    db.close()
    tmp.replace(dest)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else default
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (folder / "queue.db").exists():
        raise FileExistsError("Already prepared")
    release = fetch()
    (folder / "published.json").write_text(json.dumps(release))
    build(folder, release)
