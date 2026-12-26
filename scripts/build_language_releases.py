"""Build nine-language bucket releases for published books, on disk only.

    python scripts/build_language_releases.py --database-url URL --book alice-in-wonderland
    python scripts/build_language_releases.py --database-url URL --all --jobs 6

The database must already hold the new editions (publish_languages.py), because a
release page names their document, page and block IDs. It is only read. Pages
keep the old release's documents, texts and alignments, and add the new pairs
from the alignment dataset. Nothing is uploaded or activated.
"""

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import publish_languages as publish
from publish_languages import NEW, OLD, ROOT, check, sha

LANGS = OLD + NEW


def new_documents(db, book, numbers):
    """{number: {lang: document}} for the new editions, serialized as the reader's SQL path does."""
    from fastapi.encoders import jsonable_encoder
    from sqlalchemy import select
    from sqlalchemy.orm import defer

    from api.database.models import CatalogBook, CatalogEdition, Document
    from api.routes.documents import apply_catalog_title, reader_document

    editions = {}
    for lang in NEW:
        editions[lang] = db.execute(
            select(CatalogEdition.display_title, CatalogBook.author, CatalogBook.original_lang, Document)
            .options(defer(Document.src_text))
            .join(CatalogBook, CatalogBook.book_id == CatalogEdition.book_id)
            .join(Document, Document.id == CatalogEdition.document_id)
            .where(CatalogEdition.book_id == book, CatalogEdition.lang == lang)).one_or_none()
        check(editions[lang] is not None, f"{book} has no {lang} edition. Publish it first")
    out = {}
    for number in numbers:
        out[number] = {}
        for lang, (title, author, original, doc) in editions.items():
            reader = reader_document(db, doc, number, book, original)
            apply_catalog_title(reader, doc.title, title)
            reader.author = author
            reader.cover_url = f"/api/catalog/{book}/cover"
            document = jsonable_encoder(reader)
            document.pop("reading_view", None)  # Attached again on every request.
            out[number][lang] = document
    return out


def page_responses(book, number, blob, documents, translations):
    """Every direction's reader response for one page."""
    from api.schemas.align import AlignResponse
    from api.services.catalog_bucket import expand_page, read_page

    old = expand_page(blob)["documents"]
    documents = {**old, **documents}
    out = {}
    for reading in LANGS:
        for reference in LANGS:
            if reading == reference:
                continue
            if reading in OLD and reference in OLD:
                out[reading, reference] = read_page(blob, book, number, reading, reference)
                continue
            text, data = translations.get((reading, reference), ("", None))
            if data is not None:
                data = AlignResponse.model_validate(data).model_dump(mode="json", by_alias=True)
            out[reading, reference] = dict(document=documents[reading], reference=text, alignment=data)
    return out


def write(folder, key, data):
    path = folder / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return dict(key=key, sha256=sha(data), bytes=len(data))


def build_release(db, book, mirror, dataset, folder, version=2):
    """Write one book's pages and manifest. Returns its release pin."""
    from api.services.catalog_bucket import pack_page

    built = publish.build_book(book, mirror, dataset)
    old = mirror.release(book)
    numbers = [page["number"] for page in built["pages"]]
    documents = new_documents(db, book, numbers)
    blobs, aligned = {}, 0
    for page in built["pages"]:
        number = page["number"]
        responses = page_responses(book, number, mirror.read(old["pages"][str(number)]),
                                   documents[number], page["translations"])
        aligned += sum(r["alignment"] is not None for r in responses.values())
        blobs[number] = pack_page(book, number, responses, version)
    release = sha(json.dumps([built["pin"]["release"], sorted(LANGS), [sha(blobs[n]) for n in numbers]]).encode())
    prefix = f"candidates/nine-lang-v1/{release[:16]}/reader/{book}"
    pages = {str(n): write(folder, f"{prefix}/pages/{n:05}.json.gz", blobs[n]) for n in numbers}

    # Illustrations are the same files. Point the new editions' image IDs at them.
    images = dict(old["images"])
    for lang in NEW:
        ids = {b["document_image_id"] for n in numbers
               for b in documents[n][lang]["pages"][0]["blocks"] if b["document_image_id"]}
        ids |= {documents[numbers[0]][lang]["cover_image_id"]} - {None}
        for image_id in ids:
            found = db.execute(_image_digest(), {"id": image_id}).scalar_one()
            matches = [e for k, e in old["images"].items()
                       if k.startswith(built["original"] + "/") and e["sha256"] == found]
            if matches:
                images[f"{lang}/{image_id}"] = matches[0]

    manifest = dict(version=1, book=book, aligned=aligned, languages=sorted(LANGS),
                    pages=pages, images=images)
    entry = write(folder, f"{prefix}/manifest.json",
                  json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode())
    replaces = {k: built["pin"][k] for k in ("sha256", "release")}
    return dict(entry, release=release, build=built["pin"]["build"], languages=sorted(LANGS), replaces=replaces)


def _image_digest():
    from sqlalchemy import text

    return text("SELECT content_sha256 FROM document_images WHERE id=:id")


def build_group(job):
    """Build several books in one process, which then needs only their part of the dataset."""
    url, books, dataset, pins, out, version = job
    os.environ["DATABASE_URL"] = url
    os.environ.pop("CATALOG_BUCKET_RELEASES", None)  # Documents must come from SQL.
    from api.database.db import SessionLocal

    mirror, pages = publish.Mirror(pins), publish.load_dataset(dataset, set(books))
    built, failed = {}, {}
    for book in books:
        db = SessionLocal()
        try:
            check(book in pages, "No aligned pages for " + book)
            built[book] = build_release(db, book, mirror, pages.pop(book), out, version)
        except ValueError as error:
            failed[book] = str(error)
        finally:
            db.close()
    return built, failed


def balanced(books, weights, count):
    """Groups of similar total weight, largest books first."""
    groups = [[0, []] for _ in range(min(count, len(books)))]
    for book in sorted(books, key=lambda b: -weights.get(b, 0)):
        smallest = min(groups, key=lambda g: g[0])
        smallest[0] += weights.get(book, 0)
        smallest[1].append(book)
    return [books for _, books in groups]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", required=True, help="SQLAlchemy URL holding the new editions")
    chosen = parser.add_mutually_exclusive_group(required=True)
    chosen.add_argument("--book", action="append")
    chosen.add_argument("--all", action="store_true")
    parser.add_argument("--jobs", type=int, default=1, help="books are divided between this many processes")
    parser.add_argument("--dataset", type=Path, nargs="+", default=publish.DATASETS)
    parser.add_argument("--pins", type=Path, help="current release pins (default: the local mirror's)")
    parser.add_argument("--out", type=Path, default=ROOT / "work/catalog-releases-9")
    parser.add_argument("--page-version", type=int, choices=(1, 2), default=2,
                        help="2 stores each text once. Deploy a reader that knows it first")
    parser.add_argument("--production", action="store_true", help="allow reading the live database")
    args = parser.parse_args()
    where = publish.guard(args.database_url, args.production)

    pins = args.pins or Path((Path.home() / ".config/babeling/catalog-mirror").read_text().strip())
    weights = {}
    for folder in args.dataset:
        for path in (folder / "results").glob("*/*.json.gz"):
            weights[path.parent.name] = weights.get(path.parent.name, 0) + 1
    books = args.book or sorted(weights)
    path = args.out / "releases.json"
    releases = json.loads(path.read_text()) if path.is_file() else {}
    print(f"Building {len(books)} releases from {where} into {args.out}", flush=True)
    jobs = [(args.database_url, group, args.dataset, pins, args.out, args.page_version)
            for group in balanced(books, weights, max(1, args.jobs))]
    failures = {}
    with ProcessPoolExecutor(len(jobs)) as pool:
        for done in as_completed([pool.submit(build_group, job) for job in jobs]):
            built, failed = done.result()
            releases.update(built)
            failures.update(failed)
            args.out.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(releases, indent=1, sort_keys=True))
            for book, pin in sorted(built.items()):
                print(f"{book}: release {pin['release'][:16]}", flush=True)
    if failures:
        sys.exit("\n".join(f"FAILED {book}: {error}" for book, error in sorted(failures.items())))


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
