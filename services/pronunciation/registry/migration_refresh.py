"""Pin receipt-level timing evidence, then revise only affected paragraphs."""

import gzip
import hashlib
import json
import os
import sqlite3
import sys

import catalog  # noqa: F401  # isort: skip
from repair_first import require

import migration_load as loader
import migration_plans as mp
from migration_media import OUT


def archive(path):
    tmp = path.with_suffix(".tmp")
    db = sqlite3.connect(tmp)
    db.execute(
        "create table marks(c text,j int,h text,lookup_sha text,voice text,transcript_sha text,method text,marks text,digest text,primary key(c,j))"
    )
    mp.con.execute("begin")
    print(
        "snapshot",
        mp.con.execute("select count(*) from alignment").fetchone(),
        flush=True,
    )
    with db:
        for (c, j), (h, l, v, kind, t, u, a, key, n) in mp.jobs.items():
            if kind == "word":
                continue
            method, marks, sha = mp.alignment(c, j, h, v, t)
            if marks:
                db.execute(
                    "insert into marks values(?,?,?,?,?,?,?,?,?)",
                    (c, j, h, key, v, mp.digest(t.encode()), method, mp.js(marks), sha),
                )
    mp.con.rollback()
    print(
        db.execute("select method,count(*) from marks group by method").fetchall(),
        flush=True,
    )
    db.close()
    tmp.replace(path)


def refresh(dest):
    mp.setup()
    dest.mkdir(exist_ok=True)
    path = dest / "alignments.db"
    if not path.exists():
        archive(path)
    marks = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    previous = {}
    mp.exact = {}
    mp.parents = {}
    for (c, j), (h, l, v, kind, t, u, *_) in mp.jobs.items():
        if c == "original" and kind == "passage":
            mp.exact[v, t] = mp.parents[v, u] = (c, j, h)

    def frozen(c, j, h, v, t):
        if (c, j) in previous:
            return previous[c, j]
        rec = marks.execute(
            "select method,marks,digest from marks where c=? and j=? and h=? and voice=? and transcript_sha=?",
            (c, j, h, v, mp.digest(t.encode())),
        ).fetchone()
        return (rec[0], json.loads(rec[1]), rec[2]) if rec else (None, None, None)

    mp.alignment = frozen
    mp.OUT = loader.OUT = dest
    index = {
        "archive_sha": hashlib.file_digest(path.open("rb"), "sha256").hexdigest(),
        "books": {},
    }
    available = {
        (c, j): sha for c, j, sha in marks.execute("select c,j,digest from marks")
    }
    for f in sorted(OUT.glob("*.plans.gz")):
        b = f.name.split(".")[0]
        changed = set()
        with gzip.open(f) as rows:
            for r in rows:
                if b"\tparagraph_hold\t" in r or b"\treader_span\t" in r:
                    changed.add(r.split(b"\t", 1)[0].decode())
                if b"\textract\t" not in r:
                    continue
                uid, v, _mode, why, c, j, h, *rest = r.decode().split("\t")
                sha = available.get((c, int(j)))
                if why == "ok":
                    expected = json.loads(rest[-1])["alignment"]
                    if sha != expected:
                        t = mp.jobs[c, int(j)][4]
                        prior = mp.wh.get((int(j), h))
                        require(
                            prior
                            and expected == mp.catalog.key("base", h, v, t, prior),
                            "alignment drift " + b + " " + h,
                        )
                        previous[c, int(j)] = ("whisper-base", prior, expected)
                elif why in ("alignment_retry", "alignment_pending") and sha:
                    changed.add(uid)
        info = index["books"][b] = {
            "base": json.loads((OUT / (b + ".manifest.json")).read_bytes())["batch"]
        }
        if not changed:
            continue
        keys = []
        with (
            gzip.open(OUT / (b + ".pane.gz")) as src,
            gzip.open(dest / (b + ".pane.gz"), "wb", compresslevel=1) as out,
        ):
            for line in src:
                _book, page, lang, _i, par, _ph, units, *_ = json.loads(line)
                if any(u[0] in changed for u in units):
                    keys.append([page, lang, par])
                    out.write(line)
        target = dest / (b + ".manifest.json")
        if not target.exists():
            mp.export(b, recheck=True)
        info.update(revision=json.loads(target.read_bytes())["batch"], paragraphs=keys)
    (dest / "preserved.json").write_text(
        mp.js([[c, j, *r] for (c, j), r in previous.items()])
    )
    (dest / "index.json").write_text(mp.js(index))


if __name__ == "__main__":
    os.umask(0o077)
    name = sys.argv[1]
    require(name.isalnum(), "revision name")
    dest = OUT / name
    if not (dest / "index.json").exists():
        refresh(dest)
    if "--load" in sys.argv:
        loader.OUT = dest
        for f in sorted(dest.glob("*.manifest.json")):
            loader.load(f.name.split(".")[0])
