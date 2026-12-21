"""Publish completed catalog bundles using the reader's shared document tables."""
import hashlib
import json
import mimetypes
from collections import defaultdict

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert

from api.database.db import SessionLocal
from api.database.models.catalog import has_catalog_form
from catalog_labels import read_labels
from api.database.models import (
    AppUser, CatalogBook, CatalogEdition, CatalogLanguagePair, Document, DocumentImage, DocumentPage, DocumentPageBlock,
    DocumentSection, PageTranslation, UserDocuments,
)
from api.schemas.align import AlignResponse
from editorial_covers import assign_editorial_cover


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def paragraphs(out, number, lang):
    data = read(out / "pages" / f"{number:05}" / f"{lang}.json")
    return [" ".join(s["target"] for s in p["sentences"]) for p in data["paragraphs"]]


def edition_pages(out, layout, original, lang):
    """Map illustrated source blocks to the corresponding translated paragraphs."""
    for physical in layout["pages"]:
        numbers = physical["catalog_pages"]
        blocks = physical["blocks"]
        if not numbers:
            yield None, physical, [b for b in blocks if b["type"] == "image"]
            continue
        if lang == original and len(numbers) == 1 and blocks:
            yield numbers[0], physical, blocks
            continue

        # Measure positions in original prose so a long translated sentence cannot
        # move a figure into the next paragraph, even across catalog page splits.
        images = []
        offset = 0
        for block in blocks:
            if block["type"] == "image":
                images.append((offset, block))
            else:
                offset += len("".join((block["text"] or "").split()))
        offset = 0
        image_index = 0
        for number in numbers:
            result = []
            source = paragraphs(out, number, original)
            for left, right in zip(source, paragraphs(out, number, lang), strict=True):
                while image_index < len(images) and images[image_index][0] <= offset:
                    result.append(images[image_index][1])
                    image_index += 1
                result.append({"type": "text", "text": right, "tag": "p"})
                offset += len("".join(left.split()))
            if number == numbers[-1]:
                result.extend(block for _, block in images[image_index:])
            yield number, physical, result


def new_pages(db, doc, pages, layout, out):
    images = {}
    by_asset = {}
    for key, asset in {**layout.get("images", {}), "__cover__": layout.get("cover")}.items():
        if not asset:
            continue
        if asset not in by_asset:
            path = (out / asset).resolve()
            if not path.is_relative_to(out.resolve()):
                raise ValueError("Invalid catalog asset path")
            data = path.read_bytes()
            row = DocumentImage(document_id=doc.id, image_key=key, href=asset,
                                media_type=mimetypes.guess_type(asset)[0], byte_length=len(data),
                                content_sha256=hashlib.sha256(data).hexdigest(), data=data)
            db.add(row)
            db.flush()
            by_asset[asset] = row.id
        images[key] = by_asset[asset]
    doc.cover_image_id = images.get("__cover__")
    tree = layout.get("sections", {})
    sections = {}
    counts = defaultdict(int)
    rows = []
    references = defaultdict(list)
    for marks in layout.get("pagination", {}).get("sections", {}).values():
        for mark in marks:
            # Sentence IDs are shared between editions. The exact character
            # offset is only meaningful in the original language.
            references[mark["page"]].append({
                "label": mark["label"], "source": mark["kind"],
                "paragraph": mark["paragraph"], "sentence": mark["sentence"],
                "sourceOffset": mark["within"], "scan": mark.get("scan"),
            })
    for index, (number, physical, blocks, page_text) in enumerate(pages, 1):
        key = physical["section_key"]
        if key not in sections:
            section = DocumentSection(document_id=doc.id, section_key=key, title=physical["section"],
                                      depth=tree.get(key, {}).get("depth", 0), order_index=len(sections), first_page_number=index,
                                      last_page_number=index)
            db.add(section)
            db.flush()
            sections[key] = section
        section = sections[key]
        section.last_page_number = index
        page = DocumentPage(document_id=doc.id, page_number=index, src_text=page_text,
                            section_id=section.id, section_page_index=counts[key])
        counts[key] += 1
        db.add(page)
        db.flush()
        rows.append(page)
        pending_refs = references.get(number)
        for i, b in enumerate(blocks):
            display = b.get("display")
            if pending_refs and b["type"] == "text":
                display = {**(display or {}), "printReferences": pending_refs}
                pending_refs = None
            db.add(DocumentPageBlock(document_page_id=page.id, block_index=i, block_type=b["type"],
                                     display=display, tag=b.get("tag"), text=b.get("text"), alt=b.get("alt"),
                                     document_image_id=images.get(b.get("image_key"))))
    for key, section in sections.items():
        parent = sections.get(tree.get(key, {}).get("parent_key"))
        if parent is not None and parent is not section:
            section.parent_section_id = parent.id
    return rows


def publish(db, out, filename, user_id=None, *, edition_revision=None):
    if (out / ".catalog-repair-pending.json").exists():
        raise ValueError("Finish the interrupted catalog repair before importing")
    if any((out / ".pending-span-audit").glob("*.json")):
        raise ValueError("Finish the queued alignment coverage review before importing")
    manifest = read(out / "complete.json")
    if manifest != read(out / "manifest.json"):
        raise ValueError("Incomplete or mismatched catalog manifest")
    original = manifest["source"]
    kind = filename.suffix.lower().lstrip(".")
    if "source_layout" in manifest:
        layout = read(out / "layout.json")
        if layout["sha256"] != manifest["source_file_sha256"] or kind not in ("epub", "pdf"):
            raise ValueError("Catalog layout does not match the input format or manifest")
    else:
        kind = "txt"
        layout = {"pages": [{"catalog_pages": [i], "blocks": [], "section_key": "txt:root",
                             "section": filename.stem} for i in range(1, manifest["pages"] + 1)]}
    title = layout.get("title") or filename.stem
    identity = digest(manifest["signature"] + layout.get("sha256", ""))
    if edition_revision:
        identity = digest(f"{identity}:{edition_revision}")
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": int(identity[:15], 16)})
    if user_id is not None and db.get(AppUser, user_id) is None:
        raise ValueError(f"No app user with ID {user_id}")

    page_builder = edition_pages
    if kind == "epub" and any(block.get("display") for page in layout["pages"] for block in page["blocks"]):
        from catalog_epub_display import formatted_pages
        page_builder = formatted_pages

    documents = {}
    for lang in manifest["languages"]:
        pages = [(number, physical, blocks,
                  "\n\n".join(b["text"] for b in blocks if b["type"] == "text" and b.get("text")))
                 for number, physical, blocks in page_builder(out, layout, original, lang)]
        full_text = "\n\n".join(p[3] for p in pages if p[3])
        # A generated edition has its own layout and immutable build identity.
        edition_hash = digest(f"catalog-v1:{identity}:{lang}")
        doc = db.scalar(select(Document).where(Document.source_kind == kind,
                        Document.src_lang == lang, Document.src_text_hash == edition_hash))
        existing_pages = None
        if doc is None and not edition_revision and lang == original and kind != "txt":
            # Prefer the exact upload already in a reader's library when its page
            # boundaries match. Never attach new links to a different text layout.
            hashes = {layout["sha256"]}
            if kind == "pdf":
                raw = filename.read_bytes()
                if hashlib.sha256(raw).hexdigest() != layout["sha256"]:
                    raise ValueError("Input PDF differs from the completed bundle")
                for version in (1, 2):
                    hasher = hashlib.sha256(f"babeling:pdf:paragraphs:v{version}\0".encode())
                    hasher.update(raw)
                    hashes.add(hasher.hexdigest())
            candidates = db.scalars(select(Document).where(
                Document.source_kind == kind, Document.src_lang == lang,
                Document.source_file_hash.in_(hashes), Document.total_pages == len(pages),
            )).all()
            for candidate in candidates:
                rows = db.scalars(select(DocumentPage).where(DocumentPage.document_id == candidate.id)
                                  .order_by(DocumentPage.page_number).with_for_update()).all()
                if [r.src_text for r in rows] == [p[3] for p in pages]:
                    doc, existing_pages = candidate, rows
                    break
        if doc is None:
            doc = Document(title=title, source_kind=kind, source_filename=filename.name,
                           source_file_hash=None if kind == "txt" else edition_hash,
                           src_text=full_text, src_text_hash=edition_hash, src_lang=lang,
                           total_pages=len(pages), source_file_title=title,
                           source_file_author=layout.get("author"), source_file_language=lang,
                           epub_images_complete=kind == "epub")
            db.add(doc)
            db.flush()
            existing_pages = new_pages(db, doc, pages, layout, out)
        if existing_pages is None:
            existing_pages = db.scalars(select(DocumentPage).where(DocumentPage.document_id == doc.id)
                                        .order_by(DocumentPage.page_number).with_for_update()).all()
        if [p.src_text for p in existing_pages] != [p[3] for p in pages]:
            raise ValueError(f"Catalog page layout changed for document {doc.id}")
        documents[lang] = (doc.id, {number: row.id for (number, *_), row in zip(pages, existing_pages)
                                    if number is not None})
        if user_id is not None:
            db.execute(insert(UserDocuments).values(user_id=user_id, document_id=doc.id)
                       .on_conflict_do_nothing(index_elements=["user_id", "document_id"]))

    for number in range(1, manifest["pages"] + 1):
        page_ids = {lang: pages[number] for lang, (_, pages) in documents.items()}
        existing = set(tuple(row) for row in db.execute(select(PageTranslation.document_page_id,
                   PageTranslation.src_lang, PageTranslation.tgt_lang)
                   .where(PageTranslation.document_page_id.in_(page_ids.values()))))
        texts = {lang: "\n\n".join(paragraphs(out, number, lang)) for lang in page_ids}
        for src, tgt in manifest["pairs"]:
            payload = AlignResponse.model_validate(read(out / "pages" / f"{number:05}" / f"{src}-{tgt}.json"))
            direct = payload.model_dump(by_alias=True)
            reverse = {**direct, "src": direct["tgt"], "tgt": direct["src"],
                       "align": {"srcToTgt": direct["align"]["tgtToSrc"],
                                 "tgtToSrc": direct["align"]["srcToTgt"]}}
            for a, b, alignment in ((src, tgt, direct), (tgt, src, reverse)):
                if (page_ids[a], a, b) not in existing:
                    db.add(PageTranslation(document_page_id=page_ids[a], src_lang=a, tgt_lang=b,
                                           translated_text=texts[b], alignment_data=alignment))
        db.flush()
    return {lang: doc_id for lang, (doc_id, _) in documents.items()}


def upsert_catalog_book(db, book_id, metadata):
    insert_only = {}
    if has_catalog_form(db):
        # Older launch files still carry the original, mixed-purpose tags.
        labels = read_labels()["works"].get(book_id)
        if labels is None:
            raise ValueError(f"Add reviewed catalog labels for {book_id} before publishing")
        # A subsequent import must never replace the first source tags.
        insert_only["original_genres"] = metadata["genres"]
        metadata = {**metadata, **labels}
    db.execute(insert(CatalogBook).values(book_id=book_id, **metadata, **insert_only)
               .on_conflict_do_update(index_elements=["book_id"], set_=metadata))


def import_catalog(out, filename, user_id=None, catalog_entry=None, *, edition_revision=None):
    with SessionLocal.begin() as db:
        if catalog_entry is None:
            return publish(db, out, filename, user_id, edition_revision=edition_revision)

        book_id = catalog_entry["id"]
        manifest = read(out / "complete.json")
        expected_file = catalog_entry["file"]
        if "source_layout" not in manifest:
            expected_file = catalog_entry.get("legacy_file", expected_file)
        if (out.name != book_id or filename.name != expected_file
                or manifest["source"] != catalog_entry["source"]):
            raise ValueError("Catalog ID, source file or source language does not match the bundle")
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id, 0))"), {"id": book_id})
        documents = publish(db, out, filename, user_id, edition_revision=edition_revision)
        assign_editorial_cover(db, book_id, documents.values())
        metadata = dict(title=catalog_entry["title"], author=catalog_entry["author"],
                        original_lang=manifest["source"], genres=catalog_entry["genres"],
                        cover_path=catalog_entry.get("cover_path"), source_url=catalog_entry.get("edition"),
                        build_signature=manifest["signature"])
        upsert_catalog_book(db, book_id, metadata)

        # Replace only this title's catalog pointers. Old reader documents and progress can survive a rebuild.
        db.execute(delete(CatalogLanguagePair).where(CatalogLanguagePair.book_id == book_id))
        db.execute(delete(CatalogEdition).where(CatalogEdition.book_id == book_id))
        db.execute(insert(CatalogEdition), [
            dict(book_id=book_id, lang=lang, document_id=document_id,
                 display_title=catalog_entry.get("titles", {}).get(lang, metadata["title"]))
            for lang, document_id in documents.items()
        ])
        db.execute(insert(CatalogLanguagePair), [
            dict(book_id=book_id, reading_lang=src, reference_lang=tgt)
            for left, right in manifest["pairs"] for src, tgt in ((left, right), (right, left))
        ])
        return documents
