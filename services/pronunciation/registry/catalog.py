"""Local, single-writer build ledger. Only accepted receipts cross from the controller."""

import argparse
import csv
import fcntl
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(ROOT / "services/api/src")]
from prepare import default, digest


def key(*parts):
    return digest(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode())


def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS take(
      run TEXT, job INTEGER, unit INTEGER, lang TEXT, kind TEXT, voice TEXT,
      lookup TEXT, master TEXT, bytes INTEGER, live INTEGER DEFAULT 1,
      PRIMARY KEY(run,job,master));
    CREATE UNIQUE INDEX IF NOT EXISTS live_job ON take(run,job) WHERE live=1;
    CREATE INDEX IF NOT EXISTS lookup ON take(lookup);
    CREATE TABLE IF NOT EXISTS build(
      master TEXT, recipe TEXT, metadata TEXT, error TEXT, PRIMARY KEY(master,recipe));
    """)


def ingest(src, db, run):
    # Sentence campaigns share the edition signature and reuse original job IDs.
    # Never run the original queue's retirement query on their receipts.
    if src.execute(
        "SELECT 1 FROM meta WHERE key='scope' AND value='sentence-v1'"
    ).fetchone():
        raise ValueError("Use handoff.py for the separate sentence campaign")
    # A read transaction sees a consistent queue even if workers finish mid-import.
    db.execute("CREATE TEMP TABLE seen(job INTEGER PRIMARY KEY, master TEXT)")
    db.executemany(
        "INSERT INTO seen VALUES (?,?)",
        src.execute("SELECT id,sha FROM jobs WHERE state='accepted'"),
    )
    db.execute(
        """UPDATE take SET live=0 WHERE run=? AND live=1 AND NOT EXISTS
      (SELECT 1 FROM seen WHERE seen.job=take.job AND seen.master=take.master)""",
        (run,),
    )
    existing = dict(
        db.execute("select job,master from take where live=1 and run=?", (run,))
    )

    def rows():
        for jid, uid, lang, kind, voice, text, sha, size in src.execute("""
        SELECT j.id,u.id,u.lang,u.kind,j.voice,u.text,j.sha,j.bytes FROM jobs j
        JOIN units u ON j.unit=u.id WHERE j.state='accepted'"""):
            if existing.get(jid) == sha:
                continue
            if len(sha) != 64 or bytes.fromhex(sha).hex() != sha:
                raise ValueError(jid)
            yield (
                run,
                jid,
                uid,
                lang,
                kind,
                voice,
                key("frozen-v1", run, lang, kind, voice, text),
                sha,
                size,
            )

    db.executemany(
        """INSERT INTO take VALUES(?,?,?,?,?,?,?,?,?,1)
       ON CONFLICT(run,job,master) DO UPDATE SET live=1""",
        rows(),
    )
    db.commit()
    print(
        "Indexed",
        db.execute("SELECT COUNT(*) FROM seen").fetchone()[0],
        "accepted receipts",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["index", "page", "export"])
    parser.add_argument("--run", type=Path, default=default)
    parser.add_argument("--store", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/audio-registry")
    parser.add_argument("--book", default="pinocchio")
    parser.add_argument("--page", type=int, default=94)
    parser.add_argument(
        "--through", type=int, help="Last page in an inclusive page range"
    )
    parser.add_argument("--voice", default="esESf21-v1")
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    with (
        (out / "lock").open("a") as lock,
        closing(sqlite3.connect(out / "ledger.db")) as db,
        closing(
            sqlite3.connect(
                (args.run.resolve() / "queue.db").as_uri() + "?mode=ro", uri=True
            )
        ) as src,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        setup(db)
        src.execute("BEGIN")
        run = src.execute("select value from meta where key='signature'").fetchone()[0]
        if args.action == "index":
            ingest(src, db, run)
        elif args.action == "export":
            tmp = out / "takes.tmp"
            with tmp.open("w") as f:
                csv.writer(f).writerows(
                    db.execute(
                        """SELECT lookup,master,run,job,voice,lang,kind,bytes
                FROM take WHERE live=1 AND run=? ORDER BY job""",
                        (run,),
                    )
                )
            tmp.replace(out / "takes.csv")
        else:
            from build import page

            end = args.page if args.through is None else args.through
            pages = src.execute(
                """
                SELECT DISTINCT s.page FROM spans s JOIN jobs j ON j.unit=s.unit
                WHERE book=? AND page BETWEEN ? AND ? AND voice=? ORDER BY s.page
            """,
                (args.book, args.page, end, args.voice),
            ).fetchall()
            if not pages:
                parser.error("No matching book, page and voice")
            src.rollback()
            for (number,) in pages:
                args.page = number
                src.execute("BEGIN")
                page(args, src, db, run)


if __name__ == "__main__":
    main()
