"""Approved per-work metadata shared by the Browse preview and publisher."""
import json
from pathlib import Path

LABELS = Path(__file__).resolve().parents[1] / "apps/web/lib/catalogLabels.json"


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate catalog label key")
    return result


def read_labels():
    data = json.loads(LABELS.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    for book_id, work in data["works"].items():
        genres = work["genres"]
        if (work["form"] not in data["forms"] or not isinstance(genres, list)
                or not 1 <= len(genres) <= 3 or len(set(genres)) != len(genres)
                or not set(genres).issubset(data["genres"])):
            raise ValueError(f"Invalid form or genre for {book_id}")
    return data


def migrate(db, labels):
    """One metadata-only transaction, with no partial matches or silent omissions."""
    db.execute("SET LOCAL lock_timeout = '3s'")
    db.execute("LOCK TABLE catalog_books IN SHARE ROW EXCLUSIVE MODE")
    ids = {row[0] for row in db.execute("SELECT book_id FROM catalog_books")}
    diff = ids.symmetric_difference(labels["works"])
    if diff:
        raise ValueError(f"Review unmatched catalog IDs: {sorted(diff)}")
    db.execute("ALTER TABLE catalog_books ADD COLUMN IF NOT EXISTS form text, "
               "ADD COLUMN IF NOT EXISTS original_genres text[]")
    db.execute("UPDATE catalog_books SET original_genres = genres WHERE original_genres IS NULL")
    changed = db.execute("""
        UPDATE catalog_books b SET form = t.form, genres = t.genres
        FROM jsonb_to_recordset(%s::jsonb) AS t(book_id text, form text, genres text[])
        WHERE b.book_id = t.book_id AND (b.form,b.genres) IS DISTINCT FROM (t.form,t.genres)
        RETURNING b.book_id
    """, (json.dumps([dict(book_id=k, **v) for k, v in labels["works"].items()]),)).fetchall()
    db.execute("ALTER TABLE catalog_books ALTER COLUMN form SET NOT NULL, ALTER COLUMN original_genres SET NOT NULL")
    actual = {k: dict(form=f, genres=g) for k, f, g in db.execute("SELECT book_id,form,genres FROM catalog_books")}
    if actual != labels["works"]:
        raise ValueError("Labels differ after migration")
    return len(changed)
