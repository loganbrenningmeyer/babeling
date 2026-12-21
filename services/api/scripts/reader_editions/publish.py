"""Apply reviewed physical paragraph ranges to the exact catalog builds they describe."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path

from psycopg.types.json import Jsonb

MANIFEST = Path(__file__).with_name("books.jsonl")
OMIT = {"Contents", "Publisher ads", "Page artifact", "Exercises"}
MOVE = {"Notes", "Glossary", "Commentary", "Supplementary fables", "Edition metadata",
        "Illustration credit", "Transcription", "PG license", "PG header", "PG end"}


def compile_view(record, pages):
    digest = hashlib.sha256(json.dumps(pages, ensure_ascii=False).encode()).hexdigest()
    if digest != record["sha256"] or len(pages) != record["pages"]:
        raise ValueError(f"Source changed for {record['book']}")
    notes, hidden = defaultdict(list), defaultdict(set)
    for page, first, last, category in record["ranges"]:
        if category not in MOVE | OMIT or not 1 <= page <= len(pages):
            raise ValueError((page, category))
        blocks = pages[page - 1].split("\n\n")
        if not 0 <= first <= last < len(blocks):
            raise ValueError((page, first, last))
        for i in range(first, last + 1):
            if i in hidden[page]:
                raise ValueError(f"Overlapping decisions on page {page}")
            hidden[page].add(i)
            if category in MOVE:
                notes[category].append(blocks[i])
    skip, hide = [], {}
    for page, indices in sorted(hidden.items()):
        blocks = pages[page - 1].split("\n\n")
        if any(t.strip() and i not in indices for i, t in enumerate(blocks)):
            hide[str(page)] = [len(blocks), sorted(indices)]
        else:
            skip.append(page)
    if len(skip) >= len(pages):
        raise ValueError("Empty edition")
    return {"skip": skip, "hide": hide}, dict(notes)


def publish(db):
    records = {r["book"]: r for r in map(json.loads, MANIFEST.read_text().splitlines())}
    current = dict(db.execute("SELECT book_id, build_signature FROM catalog_books FOR SHARE"))
    if current != {b: r["signature"] for b, r in records.items()}:
        raise ValueError("Review the changed catalog builds before deploying")
    documents = list(db.execute("""
        SELECT e.book_id, e.document_id, d.total_pages
        FROM catalog_editions e JOIN documents d ON d.id=e.document_id FOR SHARE OF e"""))
    sources = defaultdict(list)
    for book, page, text in db.execute("""
        SELECT b.book_id, p.page_number, p.src_text FROM catalog_books b
        JOIN catalog_editions e ON e.book_id=b.book_id AND e.lang=b.original_lang
        JOIN document_pages p USING(document_id) ORDER BY b.book_id, p.page_number"""):
        if page != len(sources[book]) + 1:
            raise ValueError(f"Unexpected page sequence in {book}")
        sources[book].append(text)
    views, metadata = {}, []
    for book, record in records.items():
        views[book], notes = compile_view(record, sources[book])
        metadata.append((book, record["source"], record["urls"], record["rights"], Jsonb(notes)))
    # Preserve the actual notice from the source edition, including immediate license access in the UI.
    notice = next(t for t in metadata_notes(sources) if t.startswith("This eBook is for the use of anyone anywhere") and "located" in t)
    for book, record in records.items():
        if record["source"] == "Project Gutenberg":
            views[book]["notice"] = notice
    expected = {}
    layouts = []
    for book, doc, total in documents:
        if total != records[book]["pages"]:
            raise ValueError(f"Different pagination for {book}")
        for page, (count, _) in views[book]["hide"].items():
            expected[doc, int(page)] = count
        layouts.append((doc, current[book], Jsonb(views[book])))
    if len(layouts) != 5 * len(records):
        raise ValueError("Incomplete edition set")
    for doc, page, count in db.execute("""
        SELECT document_id, page_number, cardinality(string_to_array(src_text, E'\\n\\n'))
        FROM document_pages JOIN catalog_editions USING (document_id)"""):
        if (doc, page) in expected and expected.pop((doc, page)) != count:
            raise ValueError(f"Different paragraph count on {doc}/{page}")
    if expected:
        raise ValueError("Missing mixed pages")
    with db.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO catalog_publication(book_id,source_family,source_urls,rights_note,edition_notes)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT(book_id) DO UPDATE SET
              source_family=excluded.source_family, source_urls=excluded.source_urls,
              rights_note=coalesce(catalog_publication.rights_note,excluded.rights_note),
              edition_notes=excluded.edition_notes, updated_at=now()""", metadata)
        cursor.executemany("""
            INSERT INTO catalog_reading_view(document_id,build_signature,revision,layout)
            VALUES (%s,%s,'core-v1',%s) ON CONFLICT(document_id) DO UPDATE SET
              build_signature=excluded.build_signature, revision=excluded.revision,
              layout=excluded.layout""", layouts)
    return len(layouts)


def metadata_notes(sources):
    for page in sources["alice-in-wonderland"]:
        yield from page.split("\n\n")


if __name__ == "__main__":
    import os
    import psycopg

    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        print("Published reading views", publish(db))
