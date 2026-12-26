"""Add the four new language editions to books that are already published.

    python scripts/publish_languages.py --database-url URL --book alice-in-wonderland
    python scripts/publish_languages.py --database-url URL --all --apply
    python scripts/publish_languages.py --database-url URL --all --activate releases.json --apply

By default the word links stay in the bucket releases: only rows pairing the
original language are written, without links, and the new languages stay hidden.
Build the releases, deploy their pins, then run --activate. `--links sql` keeps
everything in the database and shows the languages at once.

Without --apply every change is rolled back. Inputs are the frozen alignment
dataset and results, plus the release mirror the dataset was made from. Existing
documents, pages and translations are never changed. New editions use the same
physical page numbers and paragraph IDs as the published ones.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for package in ("scripts", "services/api/src"):
    sys.path.insert(0, str(ROOT / package))

import catalog_gpu as gpu  # noqa: E402

OLD, NEW = gpu.OLD, gpu.NEW


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


# Stray control characters (one page has a NUL) cannot be stored. An invisible
# space takes their place, so no word position moves.
# The full run, then the opening pages of Grimms Märchen that it had left out.
DATASETS = [ROOT / "work/catalog-gpu-9", ROOT / "work/catalog-grimms-opening/gpu"]
CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# ---- inputs ---------------------------------------------------------------


class Mirror:
    """Checksum-verified release objects from the local catalog backup."""

    def __init__(self, pins_file):
        from api.services.catalog_storage import _Mirror

        pins_file = Path(pins_file).resolve()
        self.pins = json.loads(pins_file.read_text())
        key = next(iter(self.pins.values()))["key"]
        root = next(d for d in pins_file.parents
                    if (d / key).is_file() or (d / key.removeprefix("copies/")).is_file())
        self.store = _Mirror(root)  # The reader's own key-to-file rules.

    def read(self, entry):
        with self.store.get_object(Bucket="mirror", Key=entry["key"])["Body"] as body:
            data = body.read()
        check(sha(data) == entry["sha256"], "Release object checksum mismatch " + entry["key"])
        return data

    def release(self, book):
        check(book in self.pins, "No release pin for " + book)
        return json.loads(self.read(self.pins[book]))


def load_dataset(folders, books):
    """{book: {number: (page, edges)}} for the wanted books, with receipts verified."""
    out = {}
    for folder in folders:
        for book, pages in load_folder(folder, books).items():
            have = out.setdefault(book, {})
            check(not have.keys() & pages.keys(), "Two datasets hold the same page of " + book)
            have.update(pages)
    return out


def load_folder(folder, books):
    manifest = json.loads((folder / "full/manifest.json").read_bytes())
    check(manifest["pairs"] == [list(p) for p in gpu.PAIRS], "Unknown dataset format")
    dataset = sha(gpu.encode(manifest))
    out = {}
    for shard in manifest["shards"]:
        for page in gpu.unpack(folder / "full" / shard["file"], shard["digest"]):
            if books is not None and page["book"] not in books:
                continue
            path = folder / "results" / page["book"] / f'{page["page"]:05}.json.gz'
            record = gpu.unpack(path, path.with_suffix(".sha256").read_text().strip())
            check(
                record["identity"]["dataset"] == dataset and record["page"] == sha(gpu.encode(page)),
                f"Stale result {path}",
            )
            gpu.validate_page(page)
            for lang in NEW:
                pane = page["panes"][lang]
                for part in ("words", "spaces"):
                    pane[part] = [CONTROL.sub("\u200b", text) for text in pane[part]]
            out.setdefault(page["book"], {})[page["page"]] = (page, record["edges"])
    return out


# ---- building one page ----------------------------------------------------


def new_pane(compact, slots):
    """The reader's pane for a new language. Paragraph and sentence IDs are the published ones."""
    pane = dict(
        words=list(compact["words"]), spaces=list(compact["spaces"]), sentIds=[], parIds=[],
        sentToParIds={}, sentToWordIds={}, parToSentIds={}, parToWordIds={},
    )
    start = 0
    for (pid, sid), stop in zip(slots, compact["ends"], strict=True):
        ids = list(range(start, stop))
        pane["sentIds"] += [sid] * len(ids)
        pane["parIds"] += [pid] * len(ids)
        pane["sentToParIds"][str(sid)] = pid
        pane["sentToWordIds"][str(sid)] = ids
        pane["parToSentIds"].setdefault(str(pid), []).append(sid)
        pane["parToWordIds"].setdefault(str(pid), []).extend(ids)
        start = stop
    return pane


def full_indices(compact, published, slots):
    """Map the dataset's compacted word indices back into the published pane."""
    out, start = [], 0
    for (_, sid), stop in zip(slots, compact["ends"], strict=True):
        ids = published["sentToWordIds"][str(sid)]
        check(
            len(ids) == stop - start
            and [published["words"][i] for i in ids] == compact["words"][start:stop],
            f"Published sentence {sid} changed",
        )
        out += ids
        start = stop
    return out


def alignment(left, right, edges, left_ids, right_ids, version):
    forward, backward = {}, {}
    for i, j in edges:
        a, b = left_ids[i], right_ids[j]
        forward.setdefault(a, set()).add(b)
        backward.setdefault(b, set()).add(a)
    listed = lambda links: {str(k): sorted(v) for k, v in sorted(links.items())}
    return dict(
        src=left, tgt=right, readerAlignmentVersion=version,
        align=dict(srcToTgt=listed(forward), tgtToSrc=listed(backward)),
    )


def reverse(data):
    return dict(
        data, src=data["tgt"], tgt=data["src"],
        align=dict(srcToTgt=data["align"]["tgtToSrc"], tgtToSrc=data["align"]["srcToTgt"]),
    )


def pane_text(pane):
    return "".join(w + s for w, s in zip(pane["words"], pane["spaces"], strict=True))


def released_panes(release_page, original):
    """Published panes and page text for the existing languages."""
    panes, texts = {}, {}
    for key, data in release_page["alignments"].items():
        if data is None:
            continue
        for lang, side in zip(key.split("-"), ("src", "tgt"), strict=True):
            check(panes.setdefault(lang, data[side]) == data[side], "Published panes disagree on " + lang)
    for key, direction in release_page["directions"].items():
        texts[key.split("-")[1]] = direction["text"]
    return panes, texts


def page_translations(page, edges, release_page):
    """{(reading, reference): (reference text, alignment)} for every pair with a new language."""
    original, slots = page["original"], page["slots"]
    published, texts = released_panes(release_page, original)
    panes, ids, version = {}, {}, 0
    for lang in OLD:
        panes[lang] = published[lang]
        ids[lang] = full_indices(page["panes"][lang], published[lang], slots)
    for lang in NEW:
        panes[lang] = new_pane(page["panes"][lang], slots)
        ids[lang] = range(len(panes[lang]["words"]))
        texts[lang] = pane_text(panes[lang])
    for data in release_page["alignments"].values():
        if data:
            version = data.get("readerAlignmentVersion", 0)
            break
    out = {}
    for a, b in gpu.PAIRS:
        data = alignment(panes[a], panes[b], edges[f"{a}-{b}"], ids[a], ids[b], version)
        out[a, b] = texts[b], data
        out[b, a] = texts[a], reverse(data)
    return out


def paragraph_display(block):
    """Keep the published block's layout. Text runs belong to the other language."""
    display = {k: v for k, v in (block.get("display") or {}).items() if k != "runs"}
    return display or None


def new_blocks(page, lang, template, original_pids):
    """Blocks for one new-language page: translated paragraphs with the published images."""
    text_blocks = [b for b in template if b["block_type"] == "text"]
    images = []  # (number of text blocks before it, block)
    seen = 0
    for block in template:
        if block["block_type"] == "text":
            seen += 1
        else:
            images.append((seen, block))
    matched = len(text_blocks) == len(original_pids)
    paragraphs = []
    if page is not None:
        compact, start = page["panes"][lang], 0
        for (pid, _), stop in zip(page["slots"], compact["ends"], strict=True):
            text = "".join(a + b for a, b in zip(compact["words"][start:stop], compact["spaces"][start:stop]))
            if paragraphs and paragraphs[-1][0] == pid:
                paragraphs[-1][1] += text
            else:
                paragraphs.append([pid, text])
            start = stop
    blocks = []
    for pid, text in paragraphs:
        position = original_pids.index(pid) if pid in original_pids else len(text_blocks)
        while images and images[0][0] <= position:
            blocks.append(images.pop(0)[1])
        source = text_blocks[position] if matched else {}
        blocks.append(dict(
            block_type="text", tag=source.get("tag") or "p", text=text.rstrip(), alt=None,
            display=paragraph_display(source), document_image_id=None,
        ))
    blocks += [block for _, block in images]
    return blocks


def build_book(book, mirror, dataset):
    """Everything to insert for one book, checked against its release. No database."""
    from api.services.catalog_bucket import expand_page

    manifest = mirror.release(book)
    numbers = sorted(map(int, manifest["pages"]))
    check(numbers == list(range(1, len(numbers) + 1)), "Release pages are not contiguous")
    check(set(dataset) <= set(numbers), "Dataset has pages the release lacks")
    original, documents, pages = None, None, []
    for number in numbers:
        entry = manifest["pages"][str(number)]
        release_page = expand_page(mirror.read(entry))
        docs = release_page["documents"]
        original = docs[next(iter(docs))]["original_lang"]
        page, edges = dataset.get(number, (None, None))
        translations, original_pids = {}, []
        published, _ = released_panes(release_page, original)
        if original in published:
            original_pids = sorted(map(int, published[original]["parToSentIds"]))
        if page is not None:
            check(page["mirror"] == entry["sha256"], f"Page {number} was aligned against another release")
            check(page["original"] == original, "Original language differs")
            translations = page_translations(page, edges, release_page)
        template = docs[original]["pages"][0]
        editions = {}
        for lang in NEW:
            blocks = new_blocks(page, lang, template["blocks"], original_pids)
            text = "\n\n".join(b["text"] for b in blocks if b["block_type"] == "text")
            if page is not None:
                expected = pane_text(new_pane(page["panes"][lang], page["slots"])).rstrip()
                check(text == expected, f"Page {number} {lang} text does not match its tokens")
            editions[lang] = dict(blocks=blocks, text=text)
        pages.append(dict(
            number=number, editions=editions, translations=translations,
            aligned=page is not None, page_ids={l: d["pages"][0]["id"] for l, d in docs.items()},
        ))
        if documents is None:
            documents = {lang: doc for lang, doc in docs.items()}
    images = {}
    for key, entry in manifest["images"].items():
        if key.startswith(original + "/"):
            images[int(key.split("/")[1])] = entry
    return dict(book=book, pin=mirror.pins[book], original=original, documents=documents,
                pages=pages, images=images)


# ---- database ---------------------------------------------------------------


def publish_book(db, built, mirror, titles, links="release"):
    """Insert what is missing. Returns counts. The caller owns the transaction."""
    from sqlalchemy import select, text
    from sqlalchemy.dialects.postgresql import insert

    from api.database.models import (
        CatalogBook, CatalogEdition, CatalogLanguagePair, Document, DocumentImage, DocumentPage,
        DocumentPageBlock, DocumentSection, PageTranslation,
    )
    from api.schemas.align import AlignResponse
    from api.services.catalog_payloads import IN_RELEASE

    book, original = built["book"], built["original"]
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id, 0))"), {"id": book})
    row = db.get(CatalogBook, book)
    check(row is not None, "Book is not published: " + book)
    check(row.build_signature == built["pin"]["build"] and row.catalog_release == built["pin"]["release"],
          "The database publishes another build of " + book)
    held = db.scalar(text("SELECT hold_reason FROM catalog_publication WHERE book_id=:b"), {"b": book})
    if held:
        return dict(held=held)
    editions = dict(db.execute(select(CatalogEdition.lang, CatalogEdition.document_id)
                               .where(CatalogEdition.book_id == book)).all())
    old_pages = {}
    for lang in OLD:
        check(lang in editions, f"{book} has no {lang} edition")
        check(editions[lang] == built["documents"][lang]["document_id"], f"{lang} edition differs from the release")
        old_pages[lang] = dict(db.execute(select(DocumentPage.page_number, DocumentPage.id)
                                          .where(DocumentPage.document_id == editions[lang])).all())
        check(old_pages[lang] == {p["number"]: p["page_ids"][lang] for p in built["pages"]},
              f"{lang} pages differ from the release")
    source = db.get(Document, editions[original])
    view = db.execute(text("""SELECT revision, layout FROM catalog_reading_view
        WHERE document_id=:d AND build_signature=:b"""),
        {"d": source.id, "b": row.build_signature}).first()
    skipped = set(view.layout.get("skip", [])) if view else set()
    unaligned = [p["number"] for p in built["pages"]
                 if not p["aligned"] and p["number"] not in skipped]
    missing_text = []
    for number in unaligned:
        length = db.scalar(select(DocumentPage.src_text).where(DocumentPage.id == old_pages[original][number]))
        if length.strip():
            missing_text.append(number)
    check(not missing_text, f"{book} pages with text but no translation: {missing_text[:10]}")

    counts = dict(editions=0, pages=0, translations=0, pairs=0, untitled=[])
    new_pages = {}
    for lang in NEW:
        texts = [p["editions"][lang]["text"] for p in built["pages"]]
        identity = sha(json.dumps(
            ["catalog-add-v1", book, row.build_signature, lang,
             [p["editions"][lang]["blocks"] for p in built["pages"]]],
            ensure_ascii=False, sort_keys=True).encode())
        title = titles.get(book, {}).get(lang)
        if not title:
            counts["untitled"].append(lang)
            title = row.title
        if lang in editions:
            doc = db.get(Document, editions[lang])
            check(doc.src_text_hash == identity, f"{book} already has a different {lang} edition")
            new_pages[lang] = dict(db.execute(select(DocumentPage.page_number, DocumentPage.id)
                                              .where(DocumentPage.document_id == doc.id)).all())
            continue
        kind = source.source_kind
        doc = Document(
            title=title, source_kind=kind, source_filename=source.source_filename,
            source_file_hash=None if kind == "txt" else identity,
            src_text="\n\n".join(t for t in texts if t), src_text_hash=identity, src_lang=lang,
            total_pages=len(built["pages"]), source_file_title=title,
            source_file_author=source.source_file_author, source_file_language=lang,
            epub_images_complete=source.epub_images_complete, editorial_cover_id=source.editorial_cover_id,
        )
        db.add(doc)
        db.flush()

        images = {}
        wanted = {b["document_image_id"] for p in built["pages"] for b in p["editions"][lang]["blocks"]
                  if b["document_image_id"]}
        cover = built["documents"][original].get("cover_image_id")
        for old_id in wanted | ({cover} if cover else set()):
            old = db.get(DocumentImage, old_id)
            check(old is not None and old.document_id == source.id, f"Unknown image {old_id}")
            entry = built["images"].get(old_id)
            data = old.data if not entry or sha(old.data) == old.content_sha256 else mirror.read(entry)
            check(sha(data) == old.content_sha256, f"Image {old_id} bytes are unavailable")
            image = DocumentImage(document_id=doc.id, image_key=old.image_key, href=old.href,
                                  media_type=old.media_type, byte_length=len(data),
                                  content_sha256=old.content_sha256, data=data)
            db.add(image)
            db.flush()
            images[old_id] = image.id
        doc.cover_image_id = images.get(cover)

        # Section headings stay in the original language, as in published editions.
        sections, by_source = {}, {}
        for old in db.scalars(select(DocumentSection).where(DocumentSection.document_id == source.id)
                              .order_by(DocumentSection.order_index)):
            section = DocumentSection(
                document_id=doc.id, section_key=old.section_key, title=old.title, depth=old.depth,
                order_index=old.order_index, first_page_number=old.first_page_number,
                last_page_number=old.last_page_number)
            db.add(section)
            db.flush()
            sections[old.id] = section
            by_source[old.id] = old.parent_section_id
        for old_id, parent in by_source.items():
            if parent is not None:
                sections[old_id].parent_section_id = sections[parent].id

        source_pages = {p.page_number: p for p in db.scalars(
            select(DocumentPage).where(DocumentPage.document_id == source.id))}
        rows = []
        for item in built["pages"]:
            old = source_pages[item["number"]]
            section = sections.get(old.section_id)
            page = DocumentPage(
                document_id=doc.id, page_number=item["number"], src_text=item["editions"][lang]["text"],
                section_id=section.id if section else None, section_page_index=old.section_page_index)
            db.add(page)
            rows.append((page, item))
        db.flush()
        for page, item in rows:
            for index, block in enumerate(item["editions"][lang]["blocks"]):
                db.add(DocumentPageBlock(
                    document_page_id=page.id, block_index=index, block_type=block["block_type"],
                    tag=block.get("tag"), text=block.get("text"), alt=block.get("alt"),
                    display=block.get("display"),
                    document_image_id=images.get(block.get("document_image_id"))))
        new_pages[lang] = {page.page_number: page.id for page, _ in rows}
        if view:
            db.execute(text("""INSERT INTO catalog_reading_view(document_id, build_signature, revision, layout)
                VALUES (:d, :b, :r, CAST(:l AS jsonb))"""),
                {"d": doc.id, "b": row.build_signature, "r": view.revision,
                 "l": json.dumps({"skip": sorted(skipped), "hide": {}})})
        db.execute(insert(CatalogEdition).values(book_id=book, lang=lang, document_id=doc.id,
                                                 display_title=title))
        counts["editions"] += 1
        counts["pages"] += len(rows)
    db.flush()

    pages = {**old_pages, **new_pages}
    if links == "sql":
        counts["pairs"] = add_pairs(db, book)
    for item in built["pages"]:
        if not item["translations"]:
            continue
        ids = {lang: pages[lang][item["number"]] for lang in OLD + NEW}
        existing = set(db.execute(
            select(PageTranslation.document_page_id, PageTranslation.tgt_lang)
            .where(PageTranslation.document_page_id.in_(ids.values()))).all())
        for (reading, reference), (translated, data) in item["translations"].items():
            if (ids[reading], reference) in existing:
                continue
            if links == "release":
                # A release serves translation-to-translation pairs without a row.
                if original not in (reading, reference):
                    continue
                payload = IN_RELEASE
            else:
                payload = AlignResponse.model_validate(data).model_dump(mode="json", by_alias=True)
            db.add(PageTranslation(document_page_id=ids[reading], src_lang=reading, tgt_lang=reference,
                                   translated_text=translated, alignment_data=payload))
            counts["translations"] += 1
        db.flush()
    return counts


def add_pairs(db, book):
    """Register every direction with a new language. The library lists what is registered."""
    from sqlalchemy.dialects.postgresql import insert

    from api.database.models import CatalogLanguagePair

    added = 0
    for a, b in gpu.PAIRS:
        for reading, reference in ((a, b), (b, a)):
            added += len(db.execute(
                insert(CatalogLanguagePair)
                .values(book_id=book, reading_lang=reading, reference_lang=reference)
                .on_conflict_do_nothing().returning(CatalogLanguagePair.book_id)).all())
    return added


def activate_book(db, book, pin):
    """Switch to the nine-language release and show its pairs in one transaction.

    The servers must already hold this pin, in CATALOG_BUCKET_TRANSITION or
    CATALOG_BUCKET_RELEASES.
    """
    from sqlalchemy import select, text

    from api.database.models import CatalogBook, CatalogEdition

    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id, 0))"), {"id": book})
    row = db.get(CatalogBook, book)
    check(row is not None and row.build_signature == pin["build"], "Release is for another build of " + book)
    check(set(NEW) <= set(pin.get("languages", ())), "Release lacks a new language: " + book)
    editions = set(db.scalars(select(CatalogEdition.lang).where(CatalogEdition.book_id == book)))
    check(set(NEW) <= editions, f"{book} is not published in every new language")
    old = pin["replaces"]
    check(row.catalog_release in (old["release"], pin["release"]), "Another release is live for " + book)
    previous, row.catalog_release = row.catalog_release, pin["release"]
    db.flush()
    # Modern spelling is tied to one release. The original pages are the same in this one.
    spelling = db.execute(text("UPDATE catalog_spelling SET release_sha=:new WHERE release_sha=:old"),
                          {"new": pin["sha256"], "old": old["sha256"]}).rowcount
    return dict(previous=previous, release=pin["release"], pairs=add_pairs(db, book), spelling=spelling)


def guard(url, production):
    from sqlalchemy.engine import make_url

    target = make_url(url)
    live = target.database == "railway" or target.port == 15432
    check(production or not live, "That is the live database. Pass --production to publish there.")
    return f"{target.host}:{target.port}/{target.database}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", required=True, help="SQLAlchemy URL of the reader database")
    chosen = parser.add_mutually_exclusive_group(required=True)
    chosen.add_argument("--book", action="append")
    chosen.add_argument("--all", action="store_true")
    parser.add_argument("--dataset", type=Path, nargs="+", default=DATASETS)
    parser.add_argument("--pins", type=Path,
                        help="release pins (default: ~/.config/babeling/catalog-mirror)")
    parser.add_argument("--titles", type=Path, help='JSON {"book": {"ja": "title"}}')
    parser.add_argument("--links", choices=("release", "sql"), default="release",
                        help="where the new word links are kept")
    parser.add_argument("--activate", type=Path, metavar="RELEASES_JSON",
                        help="switch published books to these releases and show their new languages")
    parser.add_argument("--apply", action="store_true", help="commit. Otherwise roll back")
    parser.add_argument("--production", action="store_true", help="allow the live database")
    args = parser.parse_args()
    where = guard(args.database_url, args.production)

    import os
    os.environ["DATABASE_URL"] = args.database_url
    from api.database.db import SessionLocal

    if args.activate:
        releases = json.loads(args.activate.read_text())
        books = args.book or sorted(releases)
        print(f"{'Activating' if args.apply else 'Dry run'}: {len(books)} books in {where}", flush=True)
        failed = []
        for book in books:
            db = SessionLocal()
            try:
                check(book in releases, "No built release for " + book)
                print(book, activate_book(db, book, releases[book]), flush=True)
                db.commit() if args.apply else db.rollback()
            except ValueError as error:
                failed.append(book)
                print(f"FAILED {book}: {error}", flush=True)
            finally:
                db.close()
        if failed:
            sys.exit(f"{len(failed)} books failed: {', '.join(failed)}")
        return

    pins = args.pins or Path((Path.home() / ".config/babeling/catalog-mirror").read_text().strip())
    mirror = Mirror(pins)
    dataset = load_dataset(args.dataset, set(args.book) if args.book else None)
    titles = json.loads(args.titles.read_text()) if args.titles else {}
    books = args.book or sorted(dataset)
    print(f"{'Publishing' if args.apply else 'Dry run'}: {len(books)} books into {where}", flush=True)
    failed = []
    for number, book in enumerate(books, 1):
        try:
            check(book in dataset, "No aligned pages for " + book)
            built = build_book(book, mirror, dataset[book])
            db = SessionLocal()
            try:
                counts = publish_book(db, built, mirror, titles, args.links)
                db.commit() if args.apply else db.rollback()
            finally:
                db.close()
            print(f"[{number}/{len(books)}] {book}: {counts}", flush=True)
        except ValueError as error:
            failed.append(book)
            print(f"[{number}/{len(books)}] FAILED {book}: {error}", flush=True)
    if failed:
        sys.exit(f"{len(failed)} books failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
