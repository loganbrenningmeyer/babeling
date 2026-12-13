"""Refresh display metadata on published catalog blocks. Default is a read-only dry run.

From the repository root, with the API environment active and DATABASE_URL set:
  PYTHONPATH=services/api/src python scripts/catalog_epub_display.py --selection RELEASE.json
Add --book contes-de-perrault to limit scope, --report FILE for JSON, or --apply to write.
"""
import argparse
import hashlib
import json
import re
from itertools import groupby
from pathlib import Path

from sqlalchemy import create_engine, text

from api.database.dev_tunnel import database_connection
from api.parsing.epub import EpubParser
from catalog_database import edition_pages, paragraphs, read


class Mismatch(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Mismatch(message)


def compact(value):
    return "".join(value.split())


def attach_display(entry):
    bundle = Path(entry["bundle"])
    layout = read(bundle / "layout.json")
    manifest = read(bundle / "manifest.json")
    raw = Path(entry["input_path"]).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == layout["sha256"] == manifest["source_file_sha256"],
            "EPUB bytes differ from released input")
    require(manifest == read(bundle / "complete.json") and manifest["source"] == entry["source"],
            "Release manifest mismatch")
    parsed = EpubParser().build_document(epub_bytes=raw)
    # Some releases group the same block stream under different TOC anchors.
    # An exact whole-book match includes every image, tag and text boundary.
    fields = ("type", "text", "tag", "image_key", "alt")
    old_blocks = [b for page in layout["pages"] for b in page["blocks"]]
    new_blocks = list(parsed.iter_content_blocks())
    if len(old_blocks) == len(new_blocks) and all(
        all(old.get(key) == getattr(new, key) for key in fields) for old, new in zip(old_blocks, new_blocks)
    ):
        for old, new in zip(old_blocks, new_blocks):
            old["display"] = new.display
        return bundle, layout, manifest

    # Newer parsers can discover chapters absent from the published selection. Only
    # compare the released sections, in their original order, including every block.
    sections = iter(parsed.iter_content_sections())
    for key, pages in groupby(layout["pages"], key=lambda page: page["section_key"]):
        section = next((s for s in sections if s.key == key), None)
        require(section is not None, f"Released section missing or reordered: {key}")
        fresh = iter(section.blocks)
        for page in pages:
            for old in page["blocks"]:
                block = next(fresh, None)
                require(block and all(old.get(k) == getattr(block, k)
                                      for k in fields),
                        f"EPUB block mismatch at source page {page['source_page']}")
                old["display"] = block.display
        require(next(fresh, None) is None, f"Additional EPUB blocks in released section: {key}")
    return bundle, layout, manifest


def clip_display(block, start, end, original):
    display = dict(block.get("display") or {})
    para = dict(display.get("paragraph") or {})
    if start and "indent" in para:
        para["indent"] = "0"
    if not original and display.get("verse"):
        para.pop("indent", None)
    if para:
        display["paragraph"] = para
    else:
        display.pop("paragraph", None)
    runs = display.pop("runs", None)
    if original and runs:
        if start == 0 and end == len(compact(block["text"])):
            display["runs"] = runs
        else:
            pieces = []
            offset = 0
            for run in runs:
                chars = [m.start() for m in re.finditer(r"\S", run["text"])]
                lo, hi = max(0, start - offset), min(len(chars), end - offset)
                if hi > lo:
                    piece = dict(run, text=run["text"][chars[lo]:chars[hi - 1] + 1])
                    if not pieces:
                        piece.pop("breaks", None)
                    if lo:
                        piece.pop("indent", None)
                        piece.pop("lineIndent", None)
                    pieces.append(piece)
                offset += len(chars)
            require(offset == len(compact(block["text"])), "Invalid source formatting offsets")
            display["runs"] = pieces
    return display or None


def expected_pages(bundle, layout, source, lang):
    for _, physical, blocks in formatted_pages(bundle, layout, source, lang):
        yield physical, blocks


def formatted_pages(bundle, layout, source, lang):
    """Use original paragraph ranges for both new imports and display repairs."""
    offset = index = 0
    previous = None
    for number, physical, blocks in edition_pages(bundle, layout, source, lang):
        if physical is not previous:
            previous = physical
            originals = [b for b in physical["blocks"] if b["type"] == "text"]
            index = offset = 0
        if number is None or (lang == source and len(physical["catalog_pages"]) == 1):
            yield number, physical, blocks
            continue
        texts = [b for b in blocks if b["type"] == "text"]
        for part, target in zip(paragraphs(bundle, number, source), texts, strict=True):
            require(index < len(originals), f"Extra source paragraph on catalog page {number}")
            block = originals[index]
            value = compact(block["text"])
            chunk = compact(part)
            require(chunk and value.startswith(chunk, offset), f"Source paragraph mismatch on catalog page {number}")
            end = offset + len(chunk)
            target["display"] = clip_display(block, offset, end, lang == source)
            offset = end
            if end == len(value):
                index += 1
                offset = 0
        if number == physical["catalog_pages"][-1]:
            require(index == len(originals) and offset == 0, f"Incomplete source coverage on catalog page {number}")
        yield number, physical, blocks


def plan_edition(conn, document_id, pages):
    params = {"doc": document_id}
    saved = conn.execute(text("""
        SELECT p.page_number, s.section_key, md5(p.src_text), b.id, b.block_index, b.block_type,
               b.tag, md5(b.text), i.image_key, b.alt, b.display
        FROM document_pages p JOIN document_sections s ON s.id=p.section_id
        LEFT JOIN document_page_blocks b ON b.document_page_id=p.id
        LEFT JOIN document_images i ON i.id=b.document_image_id
        WHERE p.document_id=:doc ORDER BY p.page_number,b.block_index
    """), params)
    changes = []
    for n, (physical, blocks) in enumerate(pages, 1):
        page_text = "\n\n".join(b["text"] for b in blocks if b["type"] == "text" and b["text"])
        page_hash = hashlib.md5(page_text.encode()).hexdigest()
        require(blocks, f"Empty released page {n}")
        for index, block in enumerate(blocks):
            row = next(saved, None)
            value = block.get("text")
            expected = (n, physical["section_key"], page_hash, index, block["type"], block.get("tag"),
                        hashlib.md5(value.encode()).hexdigest() if value is not None else None,
                        block.get("image_key"), block.get("alt"))
            require(row and (*row[:3], *row[4:10]) == expected, f"Stored page {n}, block {index} differs")
            if block["type"] == "text" and row.display != block.get("display"):
                changes.append({"id": row.id, "display": block.get("display")})
    require(next(saved, None) is None, "Additional stored pages or blocks")
    return changes


def content_digest(conn, doc_ids):
    """Include IDs as well as payloads so replacement pages cannot pass verification."""
    return conn.scalar(text("""
        SELECT md5(string_agg(md5(jsonb_build_array(
            p.document_id, p.id, p.page_number, p.src_text, t.id, t.src_lang, t.tgt_lang,
            t.translated_text, t.alignment_data)::text), '' ORDER BY p.id,t.id))
        FROM document_pages p LEFT JOIN page_translations t ON t.document_page_id=p.id
        WHERE p.document_id = ANY(:ids)
    """), {"ids": doc_ids})


def migrate(engine, entry, apply):
    bundle, layout, manifest = attach_display(entry)
    with engine.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE" + ("" if apply else ", READ ONLY"))
        if apply:
            conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        editions = conn.execute(text("""
            SELECT e.lang, e.document_id, b.build_signature FROM catalog_editions e
            JOIN catalog_books b ON b.book_id=e.book_id WHERE e.book_id=:book ORDER BY e.lang
        """ + (" FOR SHARE" if apply else "")), {"book": entry["id"]}).all()
        require({e.lang for e in editions} == set(manifest["languages"]), "Active edition languages differ")
        result = {}
        changes = []
        for edition in editions:
            require(edition.build_signature == manifest["signature"], "Active build signature differs")
            updates = plan_edition(conn, edition.document_id,
                                   expected_pages(bundle, layout, entry["source"], edition.lang))
            changes.extend(updates)
            result[edition.lang] = len(updates)
        if apply and changes:
            doc_ids = [e.document_id for e in editions]
            before = content_digest(conn, doc_ids)
            updated = conn.execute(text("""
                UPDATE document_page_blocks b SET display=u.display
                FROM json_to_recordset(CAST(:updates AS json)) AS u(id bigint,display json)
                WHERE b.id=u.id
            """), {"updates": json.dumps(changes)})
            require(updated.rowcount == len(changes), "Update count differs")
            require(content_digest(conn, doc_ids) == before, "Page or translation digest changed")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--book", action="append")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    entries = read(args.selection)
    if args.book:
        entries = [e for e in entries if e["id"] in args.book]
        require({e["id"] for e in entries} == set(args.book), "Unknown book")
    report = {"mode": "apply" if args.apply else "dry-run", "books": {}}
    with database_connection() as (url, _):
        engine = create_engine(url, pool_pre_ping=True)
        try:
            for entry in entries:
                try:
                    counts = migrate(engine, entry, args.apply)
                    row = {"status": "applied" if args.apply and any(counts.values()) else
                           "ready" if any(counts.values()) else "current", "changed_blocks": counts}
                except (ValueError, FileNotFoundError) as exc:
                    row = {"status": "held", "reason": str(exc)}
                report["books"][entry["id"]] = row
                print(entry["id"], json.dumps(row), flush=True)
                if args.report:
                    args.report.write_text(json.dumps(report, indent=2) + "\n")
        finally:
            engine.dispose()
    return int(any(row["status"] == "held" for row in report["books"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
