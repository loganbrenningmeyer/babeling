"""Isolated, resumable hybrid enrichment. Preparation never submits jobs."""

import argparse
from contextlib import closing
import sqlite3
from itertools import islice
from pathlib import Path
from . import enrich as e

STAGES = {"draft": False, "strict": "strict", "contrast": "contrast"}


def prepare(root, plan, base):
    with closing(e.readonly(plan)) as src:
        (digest,) = src.execute("SELECT digest FROM meta").fetchone()
        if digest != e.checksum(base):
            raise ValueError("Plan and base do not match")
        root.mkdir(parents=True, exist_ok=False)
        with closing(sqlite3.connect(root / "run.sqlite")) as db, db:
            for table in ("meta", "seed", "draft", "receipt"):
                db.execute(
                    src.execute(
                        "SELECT sql FROM sqlite_master WHERE name=?", (table,)
                    ).fetchone()[0]
                )
            db.executescript("""
              CREATE TABLE audit(id,target,stage,code,detail,request,PRIMARY KEY(id,target,stage)) WITHOUT ROWID;
              CREATE TABLE run_config(expected INTEGER);
              CREATE VIEW recovery AS SELECT d.id,d.target,s.lang,s.spelling,s.pos,s.ref,
                s.source,s.ordinal,s.gloss AS evidence,s.example,d.gloss,d.verdict
                FROM draft d JOIN seed s USING(id) WHERE d.verdict LIKE 'held:%';
            """)
            db.execute("INSERT INTO meta VALUES(?)", (digest,))
            db.executemany(
                "INSERT INTO seed VALUES(" + ",".join("?" * 15) + ")",
                src.execute(
                    "SELECT * FROM seed s NOT INDEXED WHERE " + e.SCOPES["hybrid"]
                ),
            )
            db.execute("CREATE INDEX priority ON seed(lang,freq DESC,id)")
            db.execute(
                "INSERT INTO run_config SELECT sum((length(targets)+1)/3) FROM seed"
            )
            print(digest, db.execute("SELECT expected FROM run_config").fetchone())


def export(db, folder, stage, limit=1000):
    if not 1 <= limit <= 50000:
        raise ValueError("Invalid request count")
    (digest,) = db.execute("SELECT digest FROM meta").fetchone()
    build = e.packet_builder(db)
    flag = STAGES[stage]
    size = 12 if stage == "contrast" else 32

    def jobs():
        for l in e.LANGS:
            for t in e.LANGS:
                if l == t:
                    continue
                if not flag:
                    rows = e.tasks(db, l, t, False, 0)
                else:
                    condition = "a.code IS NULL" if stage == "strict" else "a.code='OK'"
                    # Audit columns have no affinity. Unary plus lets their key be used.
                    rows = db.execute(
                        f"""SELECT s.id,s.spelling,s.pos,s.ref,s.gloss,s.example,d.gloss
                      FROM seed s JOIN draft d ON s.id=d.id AND d.target=?
                      LEFT JOIN audit a ON a.id=+s.id AND a.target=+d.target AND a.stage='strict'
                      WHERE s.lang=? AND d.verdict IS NULL AND {condition}
                      ORDER BY s.freq DESC,s.id""",
                        (t, l),
                    )
                while group := list(islice(rows, size)):
                    job = build(digest, l, t, group, flag)
                    yield job, [job["custom_id"], l, t, flag, [r[0] for r in group]]

    tmp = folder.with_suffix(".building")
    if folder.exists():
        raise FileExistsError(folder)
    tmp.mkdir()
    iterator = jobs()
    manifest = []
    for i, first in enumerate(iter(lambda: next(iterator, None), None)):
        shard = tmp / f"{i:04d}"
        shard.mkdir()
        from itertools import chain

        with (shard / "requests.jsonl").open("w") as out, (shard / "map.jsonl").open(
            "w"
        ) as index:
            count = slots = 0
            for job, meta in chain([first], islice(iterator, limit - 1)):
                out.write(e.compact(job) + "\n")
                index.write(e.compact(meta) + "\n")
                count += 1
                slots += len(meta[-1])
                if out.tell() >= 180_000_000:
                    break
        manifest.append(
            [shard.name, count, slots, e.checksum(shard / "requests.jsonl")]
        )
    if not manifest:
        tmp.rmdir()
        raise ValueError("No eligible work")
    (tmp / "manifest.json").write_text(
        e.compact(dict(digest=digest, stage=stage, shards=manifest))
    )
    tmp.rename(folder)
    print(
        len(manifest),
        "files",
        sum(m[1] for m in manifest),
        "requests",
        sum(m[2] for m in manifest),
        "slots",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action", choices=["prepare", "export", "status", "submit", "collect", "ingest"]
    )
    p.add_argument("root", type=Path)
    p.add_argument("--base", type=Path)
    p.add_argument("--plan", type=Path)
    p.add_argument("--stage", choices=STAGES)
    p.add_argument("--wave")
    p.add_argument("--shard")
    p.add_argument("--requests", type=int, default=1000)
    a = p.parse_args()
    if a.action == "prepare":
        if not a.base or not a.plan:
            p.error("Specify --base and --plan")
        return prepare(a.root, a.plan, a.base)
    with closing(
        sqlite3.connect(
            (a.root / "run.sqlite").resolve().as_uri() + "?mode=rw", uri=True
        )
    ) as db:
        if a.action == "submit" and (a.root / "preview").exists():
            raise ValueError("An offline recovery preview cannot be submitted")
        if a.action == "status":
            print(
                db.execute(
                    "SELECT verdict,count(*) FROM draft GROUP BY verdict"
                ).fetchall()
            )
            print(
                db.execute("SELECT stage,count(*) FROM audit GROUP BY stage").fetchall()
            )
            return
        if not a.wave or not a.wave.replace("-", "").isalnum():
            p.error("Specify --wave")
        folder = a.root / a.wave
        if a.action == "export":
            if not a.stage:
                p.error("Specify --stage")
            return export(db, folder, a.stage, a.requests)
        manifest = e.json.loads((folder / "manifest.json").read_text())
        if manifest["digest"] != db.execute("SELECT digest FROM meta").fetchone()[0]:
            raise ValueError("Wrong run")
        selected = [
            r
            for r in manifest["shards"]
            if r[0] == a.shard or (not a.shard and a.action != "submit")
        ]
        if not selected:
            p.error("Select a single --shard for submission")
        for name, _, _, checksum in selected:
            shard = folder / name
            if a.action == "submit":
                if e.checksum(shard / "requests.jsonl") != checksum:
                    raise ValueError("Modified requests")
                e.remote(shard, True)
            elif a.action == "collect":
                if (shard / "batch.id").exists():
                    e.remote(shard, False)
            elif (shard / "results.jsonl").exists():
                e.ingest(db, shard, shard / "results.jsonl")


if __name__ == "__main__":
    main()
