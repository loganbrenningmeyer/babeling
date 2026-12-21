"""Rehearse by default. Publish a complete verified spelling snapshot atomically."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

MANIFEST = Path(__file__).with_name("core-candidate.jsonl.gz")


def publish(db, pins):
    if (
        hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
        != "26fa77a169b93a101c0e127b1852eee095ecadfb0c416c4dc868a43766fd7f5e"
    ):
        raise ValueError(
            "Spelling manifest changed. Review the new release before publishing."
        )
    with gzip.open(MANIFEST, "rt", encoding="utf8") as f:
        rows = list(map(json.loads, f))
    if len(rows) != 6415 or sum(len(r["edits"]) for r in rows) != 23357:
        raise ValueError("Incomplete spelling release")
    db.execute("LOCK TABLE catalog_spelling IN SHARE ROW EXCLUSIVE MODE")
    pages = {
        row[0]: row[1:]
        for row in db.execute(
            """
        SELECT p.id, b.book_id, e.lang, e.document_id, p.page_number,
               b.build_signature, b.catalog_release, v.layout, sha256(convert_to(p.src_text,'UTF8'))
        FROM catalog_books b
        JOIN catalog_publication pub ON pub.book_id=b.book_id AND pub.hold_reason IS NULL
        JOIN catalog_editions e ON e.book_id=b.book_id AND e.lang=b.original_lang
        JOIN catalog_reading_view v ON v.document_id=e.document_id
            AND v.build_signature=b.build_signature AND v.revision='core-v1'
        JOIN document_pages p ON p.document_id=e.document_id
        WHERE p.id = ANY(%s) FOR SHARE
    """,
            ([r["page_id"] for r in rows],),
        )
    }
    if len(pages) != len(rows):
        raise ValueError("Missing, duplicate, held or stale edition")
    db.execute("DELETE FROM catalog_spelling")
    with db.cursor().copy(
        "COPY catalog_spelling (page_id, release_sha, layout, edits, pane_sha) FROM STDIN"
    ) as sink:
        for r in rows:
            book, lang, doc, page, build, release, layout, source = pages[r["page_id"]]
            pin = pins[book]
            hidden = layout["hide"].get(str(page), [0, []])[1]
            canonical = {
                "skip": layout["skip"],
                "hide": dict(sorted(layout["hide"].items(), key=lambda x: int(x[0]))),
            }
            layout_sha = hashlib.sha256(
                json.dumps(canonical, separators=(",", ":")).encode()
            ).hexdigest()
            if (
                (book, lang, doc, page)
                != (r["book"], r["lang"], r["document"], r["page"])
                or (pin["sha256"], pin["build"], pin["release"])
                != (r["release_sha"], build, release)
                or source.hex() != r["text_sha"]
                or layout_sha != r["layout_sha"]
                or page in layout["skip"]
                or any(e[5] in hidden for e in r["edits"])
            ):
                raise ValueError(f"Stale spelling plan for {book} p{page}")
            sink.write_row(
                (
                    r["page_id"],
                    r["release_sha"],
                    Jsonb(layout),
                    Jsonb(r["edits"]),
                    r["pane_sha"],
                )
            )
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with psycopg.connect(
        os.environ["DATABASE_URL"].replace("postgresql+psycopg:", "postgresql:")
    ) as db:
        count = publish(db, json.loads(os.environ["CATALOG_BUCKET_RELEASES"]))
        if not args.apply:
            db.rollback()
    print(count, "pages", "published" if args.apply else "rehearsed and rolled back")
