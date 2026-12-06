"""Exercise corrected, reconstructed pages through a disposable PostgreSQL reader."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

PG = Path("/opt/homebrew/opt/postgresql@17/bin")
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "scripts"))


def rehearse(temp):
    import existing_catalog_backfill as bf
    from build_catalog import edition_path, read, save
    from catalog_database import import_catalog
    from api.database.db import Base, engine, get_db
    from api.database.auth import get_current_clerk_user_id
    from api.main import app
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session

    run = ROOT / "work/catalog-parser-backfill-v2"
    slug = "platero-y-yo"
    source = run / "bundles" / slug
    entry = next(
        r for r in read(bf.RELEASE / "release-selection.json") if r["id"] == slug
    )
    lang = "de"
    src = entry["source"]
    records = [r for r in read(source / "reuse.json") if r["target"] == lang]
    ready = {r["page"]: r for r in records if r["alignment"] == "ready"}
    assert len(ready) < len(records)
    layout = read(source / "layout.json")
    # Import genuine corrected physical pages whose partial language is available.
    selected = [
        p
        for p in layout["pages"]
        if p["catalog_pages"]
        and all(n in ready for n in p["catalog_pages"])
        and any(
            ready[n]["origin"] == "reconstructed_cancelled" for n in p["catalog_pages"]
        )
    ][:3]
    numbers = [n for p in selected for n in p["catalog_pages"]]
    assert numbers
    merged = temp / "excerpt" / slug
    merged.mkdir(parents=True)
    bf.copy_layout(source, merged)
    for i, n in enumerate(numbers):
        edition_path(merged, i, src).parent.mkdir(parents=True)
        for key in (src, lang, f"{src}-{lang}"):
            shutil.copyfile(
                edition_path(source, n - 1, key), edition_path(merged, i, key)
            )
    for page in selected:
        page["catalog_pages"] = [numbers.index(n) + 1 for n in page["catalog_pages"]]
    layout["pages"] = selected
    save(merged / "layout.json", layout)
    manifest = bf.target_manifest(
        dict(read(source / "manifest.json"), pages=len(numbers)), merged, [lang]
    )
    save(merged / "manifest.json", manifest)
    bf.validate_reader_files(merged, manifest)
    save(merged / "complete.json", manifest)
    revision = bf.revision(merged)
    existing, missing = [], [lang]
    assert engine.url.database == "backfill_fixture" and engine.url.query[
        "host"
    ] == str(temp)
    Base.metadata.create_all(engine)
    docs = import_catalog(
        merged,
        Path(entry["input_path"]),
        catalog_entry=entry,
        edition_revision=revision,
    )
    with engine.connect() as conn:
        tx = conn.begin()

        def database():
            with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db] = database
        client = TestClient(app)

        def ask(method, path, **kw):
            r = client.request(method, path, **kw)
            r.raise_for_status()
            return r.json()

        rows = []
        for lang in [*existing, *missing]:
            for a, b in [(src, lang), (lang, src)]:
                uid = "backfill-fixture-" + uuid4().hex
                app.dependency_overrides[get_current_clerk_user_id] = lambda: uid
                doc = ask(
                    "POST", f"/catalog/{slug}/open", json=dict(reading=a, reference=b)
                )["documentId"]
                assert doc == docs[a]
                for page_no, number in enumerate(numbers, 1):
                    body = ask(
                        "GET", f"/documents/{doc}", params=dict(page_number=page_no)
                    )
                    page = body["pages"][0]
                    translation = ask(
                        "GET",
                        "/page_translations",
                        params=dict(
                            document_page_id=page["id"], src_lang=a, tgt_lang=b
                        ),
                    )["page_translation"]
                    align = translation["alignment_data"]
                    direct = read(edition_path(source, number - 1, f"{src}-{lang}"))
                    left, right = ("src", "tgt") if a == src else ("tgt", "src")
                    forward, inverse = (
                        ("srcToTgt", "tgtToSrc")
                        if a == src
                        else ("tgtToSrc", "srcToTgt")
                    )
                    assert body["src_lang"] == a and translation["translated_text"]
                    assert (
                        align["src"] == direct[left] and align["tgt"] == direct[right]
                    )
                    assert align["align"]["srcToTgt"] == direct["align"][forward]
                    assert align["align"]["tgtToSrc"] == direct["align"][inverse]
                    rows.append(dict(reading=a, reference=b, corrected_page=number))
        tx.rollback()
    save(
        run / "reader-rehearsal.json",
        dict(
            book=slug,
            source=src,
            target=lang,
            corrected_pages=numbers,
            sections=[p["section"] for p in selected],
            available=len(ready),
            total=len(records),
            reader=rows,
        ),
    )
    engine.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="catalog-backfill-", dir="/tmp") as tmp:
        temp = Path(tmp)
        db = temp / "pg"
        subprocess.run(
            [PG / "initdb", "-D", db, "--no-locale", "-E", "UTF8", "-A", "trust"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            [
                PG / "pg_ctl",
                "-D",
                db,
                "-o",
                f"-h '' -k {tmp} -p 55438",
                "-l",
                temp / "postgres.log",
                "-w",
                "start",
            ],
            check=True,
        )
        try:
            subprocess.run(
                [PG / "createdb", "-h", tmp, "-p", "55438", "backfill_fixture"],
                check=True,
            )
            os.environ["DATABASE_URL"] = (
                f"postgresql+psycopg:///backfill_fixture?host={tmp}&port=55438"
            )
            rehearse(temp)
        finally:
            subprocess.run(
                [PG / "pg_ctl", "-D", db, "-m", "fast", "-w", "stop"], check=True
            )
