"""Dry run only. Source is read-only. All writes go to a private PostgreSQL socket."""
import csv
import json
import os
from pathlib import Path
import subprocess
import tempfile
from collections import Counter

import psycopg
from catalog_labels import read_labels, migrate

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/catalog-label-rehearsal"
MIGRATIONS = ROOT / "services/api/migrations"
TABLES = {
    "documents": "id,total_pages,cover_image_id,editorial_cover_id",
    "catalog_books": "book_id,title,author,original_lang,genres,cover_path,source_url,build_signature,published_at,catalog_release",
    "catalog_editions": "book_id,lang,document_id,display_title",
    "catalog_language_pairs": "book_id,reading_lang,reference_lang",
    "catalog_previous_editions": "document_id,book_id,lang",
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def catalog_rows(db, table, fields):
    where = (" WHERE id IN (SELECT document_id FROM catalog_editions UNION "
             "SELECT document_id FROM catalog_previous_editions)") if table == "documents" else ""
    return db.execute(f"SELECT {fields} FROM {table}{where} ORDER BY 1,2,3").fetchall()


def snapshot():
    source = os.environ["DATABASE_URL"].replace("postgresql+psycopg:", "postgresql:", 1)
    with psycopg.connect(source, options="-c default_transaction_read_only=on") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        require(db.execute("SHOW transaction_read_only").fetchone()[0] == "on", "Source must be read-only")
        migrated = has_form(db)
        result = {}
        for table, fields in TABLES.items():
            if migrated and table == "catalog_books":
                # Reconstruct the pre-consolidation baseline after the rollout.
                fields = fields.replace(",genres,", ",original_genres,")
            result[table] = catalog_rows(db, table, fields)
        return result


def has_form(db):
    return db.execute("SELECT EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public' "
                      "AND table_name='catalog_books' AND column_name='form')").fetchone()[0]


def load(db, rows):
    db.execute("CREATE TABLE documents(id bigint PRIMARY KEY, total_pages int, cover_image_id bigint, editorial_cover_id text)")
    db.execute((MIGRATIONS / "006_curated_catalog.sql").read_text())
    payloads = (MIGRATIONS / "010_catalog_payloads.sql").read_text()
    db.execute(payloads[payloads.index("CREATE TABLE IF NOT EXISTS catalog_previous_editions"):])
    for table, fields in TABLES.items():
        with db.cursor().copy(f"COPY {table} ({fields}) FROM STDIN") as copy:
            for row in rows[table]:
                copy.write_row(row)


def verify_rows(db, rows, migrated=False):
    for table, fields in TABLES.items():
        expected = rows[table]
        if table == "catalog_books" and migrated:
            fields = fields.replace(",genres,", ",original_genres,")
        actual = catalog_rows(db, table, fields)
        require(sorted(actual) == sorted(expected), f"Unexpected changes in {table}")


def rehearse(socket):
    rows = snapshot()
    labels = read_labels()
    works = labels["works"]
    os.environ["DATABASE_URL"] = f"postgresql+psycopg:///postgres?host={socket}&port=55439"
    from api.database.db import engine, SessionLocal
    from api.routes.catalog import catalog
    from catalog_database import upsert_catalog_book

    require(engine.url.query["host"] == socket, "Wrong API database")
    with psycopg.connect(dbname="postgres", host=socket, port=55439, autocommit=True) as db:
        require(db.info.host == socket, "Wrong migration database")
        with db.transaction():
            load(db, rows)
        with SessionLocal() as session:
            before = {card["id"]: card for card in catalog(session)}
        require(set(before) == set(works), "API coverage mismatch")
        with db.transaction(force_rollback=True):
            changed = migrate(db, labels)
            verify_rows(db, rows, migrated=True)
        require(not has_form(db), "Schema rollback failed")
        verify_rows(db, rows)
        with db.transaction():
            require(migrate(db, labels) == changed, "Inconsistent change count")
        with db.transaction():
            repeat = migrate(db, labels)
            require(repeat == 0, "Second migration changed data")
        with SessionLocal.begin() as session:
            for row in rows["catalog_books"]:
                metadata = dict(zip(TABLES["catalog_books"].split(","), row, strict=True))
                book_id = metadata.pop("book_id")
                metadata.pop("published_at")
                metadata.pop("catalog_release")
                metadata["genres"] = ["Reimport test"]
                upsert_catalog_book(session, book_id, metadata)
        with SessionLocal() as session:
            after = {card["id"]: card for card in catalog(session)}
        require(after == {k: {**v, **works[k]} for k, v in before.items()}, "Publisher or API metadata mismatch")
        verify_rows(db, rows, migrated=True)
    engine.dispose()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "changes.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Book ID", "Title", "Previous tags", "New form", "New genres", "Genres changed"])
        for key, title, _, _, tags, *_ in rows["catalog_books"]:
            work = works[key]
            writer.writerow([key, title, ", ".join(tags), work["form"], ", ".join(work["genres"]), tags != work["genres"]])
    summary = dict(rows={k: len(v) for k, v in rows.items()}, changed=changed, repeat_changes=repeat,
                   genre_changes=sum(v["genres"] != before[k]["genres"] for k,v in works.items()),
                   forms=Counter(v["form"] for v in works.values()),
                   genres=Counter(g for v in works.values() for g in v["genres"]),
                   original_genres_preserved=True, rollback="passed", publisher_metadata="passed", catalog_api="passed", unchanged_links="passed")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(summary)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="labels-") as socket:
        data = Path(socket) / "pg"
        def run(*args):
            subprocess.run(args, check=True, stdout=subprocess.DEVNULL)
        run("initdb", "-D", data, "--no-locale", "-E", "UTF8", "-A", "trust")
        run("pg_ctl", "-D", data, "-o", f"-h '' -k {socket} -p 55439", "-l", Path(socket) / "pg.log", "-w", "start")
        try:
            rehearse(socket)
        finally:
            run("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")
