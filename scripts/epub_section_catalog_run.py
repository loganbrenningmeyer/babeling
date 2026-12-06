"""Stage corrected EPUB catalog editions; only the explicit run action calls providers."""

import argparse
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import json
import fcntl
from functools import lru_cache
import os
import time

import build_catalog as build
import parallel_catalog as coordinator
from api.schemas.align import AlignResponse
from catalog_backfill_runtime import paid_canary, providers, require, score_with
from existing_catalog_backfill import completed, revision, validate_reader_files
from repair_catalog import (
    TranslationResponsePayload,
    pair_request,
    structurally_valid,
    source_request,
)

RELEASE = build.ROOT / "work/catalog-translation-audit/full-50-nFpApL/six-book-release"
ROOT = build.ROOT / "work/catalog-epub-section-update"


def slots(edition):
    return [s for p in edition["paragraphs"] for s in p["sentences"]]


@lru_cache(maxsize=128)
def artifact(folder, page, lang):
    return build.read(build.edition_path(folder, page - 1, lang))


def book_lock(stack, folder):
    folder.mkdir(parents=True, exist_ok=True)
    handle = stack.enter_context((folder / ".lock").open("a"))
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def write_identity(path, value):
    if path.exists():
        require(build.read(path) == value, f"Staged identity changed: {path}")
    else:
        build.save(path, value)


def put_sentence(pane, donor, sid, par, local_id):
    """Copy one sentence into its new page-local word, sentence and paragraph indices."""
    old = donor["sentToWordIds"][str(sid)]
    new = list(range(len(pane["words"]), len(pane["words"]) + len(old)))
    for field in ("words", "spaces"):
        pane[field].extend(donor[field][i] for i in old)
    if new and new[0]:
        pane["spaces"][new[0] - 1] = " " if pane["parIds"][-1] == par else "\n\n"
    pane["sentIds"].extend([local_id] * len(old))
    pane["parIds"].extend([par] * len(old))
    pane["sentToWordIds"][local_id] = new
    pane["sentToParIds"][local_id] = par
    pane["parToSentIds"].setdefault(par, []).append(local_id)
    pane["parToWordIds"].setdefault(par, []).extend(new)
    return dict(zip(old, new))


def assemble(source_page, src, tgt, donors):
    target = deepcopy(source_page)
    links = {"srcToTgt": {}, "tgtToSrc": {}}
    panes = {
        side: {k: [] for k in ("words", "spaces", "sentIds", "parIds")}
        | {
            k: {}
            for k in ("sentToWordIds", "sentToParIds", "parToSentIds", "parToWordIds")
        }
        for side in ("src", "tgt")
    }
    versions = set()
    destinations = [
        (p["par_id"], s) for p in target["paragraphs"] for s in p["sentences"]
    ]
    for local_id, ((par, sentence), (folder, page, sid)) in enumerate(
        zip(destinations, donors, strict=True)
    ):
        original = slots(artifact(folder, page, src))[sid]["target"]
        require(
            original == sentence["target"], f"Source mismatch at {folder}:{page}:{sid}"
        )
        sentence["target"] = slots(artifact(folder, page, tgt))[sid]["target"]
        data = artifact(folder, page, f"{src}-{tgt}")
        versions.add(data["readerAlignmentVersion"])
        indices = {
            side: put_sentence(panes[side], data[side], sid, par, local_id)
            for side in panes
        }
        for key, left, right in (
            ("srcToTgt", "src", "tgt"),
            ("tgtToSrc", "tgt", "src"),
        ):
            for old, new in indices[left].items():
                if str(old) in data["align"][key]:
                    links[key][new] = [
                        indices[right][j] for j in data["align"][key][str(old)]
                    ]
    require(len(versions) == 1, "Mixed reader alignment versions")
    for pane in panes.values():
        if pane["spaces"]:
            pane["spaces"][-1] = ""
    alignment = AlignResponse.model_validate(
        {**panes, "align": links, "readerAlignmentVersion": versions.pop()}
    )
    editions = {
        lang: TranslationResponsePayload.model_validate(ed)
        for lang, ed in [(src, source_page), (tgt, target)]
    }
    require(
        structurally_valid(alignment, pair_request(editions, (src, tgt))),
        "Reassembled reader indices failed validation",
    )
    return target, alignment.model_dump(by_alias=True)


def paragraph_text(edition):
    # Ignore only whitespace at sentence boundaries. Preserve paragraph order,
    # internal word spacing, case, and punctuation.
    return [
        (p["par_id"], "".join(s["target"].strip() for s in p["sentences"]))
        for p in edition["paragraphs"]
    ]


def resume_with_released_boundaries(out, epub, src, targets, base, old):
    receipt = out / "released-boundaries.json"
    if not receipt.exists():
        requests, prompts, manifest = coordinator.resume_epub(out, epub, src, targets)
        replacements = {}
        for page, prior in old.items():
            current = artifact(out, int(page), src)
            donor = artifact(base, prior, src)
            if current == donor:
                continue
            require(
                paragraph_text(current) == paragraph_text(donor),
                f"{out.name} page {page}: paragraph text differs",
            )
            replacements[page] = prior
            requests[int(page) - 1] = source_request(
                TranslationResponsePayload.model_validate(donor)
            )
        if not replacements:
            return requests, prompts, manifest
        payload = [src, manifest["model"], prompts, [r.model_dump() for r in requests]]
        signature = hashlib.sha256(
            json.dumps(payload, ensure_ascii=False).encode()
        ).hexdigest()
        build.save(
            receipt,
            dict(
                pages=replacements, original=manifest["signature"], signature=signature
            ),
        )
    record = build.read(receipt)
    manifest = build.read(out / "manifest.json")
    require(
        manifest["signature"] in (record["original"], record["signature"]),
        "Unexpected boundary revision",
    )
    if manifest["signature"] == record["original"]:
        for page, prior in record["pages"].items():
            require(old[page] == prior, "Release page mapping changed")
            donor = artifact(base, prior, src)
            require(
                paragraph_text(artifact(out, int(page), src)) == paragraph_text(donor),
                f"{out.name} page {page}: source differs",
            )
            build.save(build.edition_path(out, int(page) - 1, src), donor)
        artifact.cache_clear()
        build.save(out / "manifest.json", dict(manifest, signature=record["signature"]))
    return coordinator.resume_epub(out, epub, src, targets)


def plan_book(spec, ledger, stack):
    slug, src, targets = spec["id"], spec["source"], spec["targets"]
    base = build.ROOT / ledger["release_bundle"]
    released = completed(base)
    require(
        released["languages"] == [src, *targets], f"{slug}: released languages changed"
    )
    require(
        revision(base) == ledger["edition_revision"],
        f"{slug}: released payload changed",
    )
    out = ROOT / "books" / slug
    book_lock(stack, out)
    epub = build.ROOT / spec["file"]
    if not (out / "manifest.json").exists():
        build.prepare_book(out, epub, src, targets)
    requests, prompts, manifest = resume_with_released_boundaries(
        out, epub, src, targets, base, ledger["whole_corrected_to_released"]
    )
    require(
        manifest["source_file_sha256"]
        == build.read(base / "manifest.json")["source_file_sha256"],
        f"{slug}: EPUB differs from released source",
    )
    require(
        len(requests) == ledger["corrected_catalog_pages"],
        f"{slug}: corrected layout changed",
    )
    old = ledger["whole_corrected_to_released"]
    changed = ledger["changed_corrected_to_released_slots"]
    require(
        set(old).isdisjoint(changed)
        and set(old) | set(changed) == {str(i + 1) for i in range(len(requests))},
        f"{slug}: invalid page coverage",
    )
    for page, prior in old.items():
        i = int(page) - 1
        require(
            artifact(out, i + 1, src) == artifact(base, prior, src),
            f"{slug} {page}: source page differs",
        )
        for name in targets + [f"{src}-{t}" for t in targets]:
            dest = build.edition_path(out, i, name)
            donor = build.edition_path(base, prior - 1, name)
            if dest.exists():
                require(
                    dest.read_bytes() == donor.read_bytes(),
                    f"{dest}: copy differs from donor",
                )
            else:
                temp = dest.with_suffix(".copy")
                temp.write_bytes(donor.read_bytes())
                os.replace(temp, dest)

    layout = build.read(out / "layout.json")
    if "sections" not in layout:
        from api.parsing.epub import EpubParser

        doc = EpubParser().build_document(epub_bytes=epub.read_bytes())
        layout["sections"] = build.epub_section_tree(doc)
        require(
            all(p["section_key"] in layout["sections"] for p in layout["pages"]),
            f"{slug}: unknown section",
        )
        build.save(out / "layout.json", layout)

    missing_text = {
        tuple(row["new"]): row["text"]
        for field in ("unmatched_slots", "other_occurrence_candidates")
        for row in ledger[field]
    }
    queued = []
    for page, locations in changed.items():
        number = int(page)
        source = artifact(out, number, src)
        donors = list(locations)
        for item in ledger.get("validated_title_page_donors", []):
            if item["new"][0] == number:
                donors[item["new"][1]] = item["donor"]
        sentences = slots(source)
        require(
            len(sentences) == len(donors), f"{slug} page {page}: segmentation differs"
        )
        if None in donors:
            require(
                all(
                    loc is None and s["target"] == missing_text.get((number, i))
                    for i, (s, loc) in enumerate(zip(sentences, donors))
                ),
                f"{slug} page {page}: missing text differs from the audit",
            )
            queued.append(number)
            continue
        for tgt in targets:
            target, links = assemble(source, src, tgt, [(base, *loc) for loc in donors])
            for name, value in ((tgt, target), (f"{src}-{tgt}", links)):
                build.save(build.edition_path(out, number - 1, name), value)

    validate_reader_files(
        out, manifest, pages=(i for i in range(len(requests)) if i + 1 not in queued)
    )
    if not queued:
        build.save(out / "complete.json", manifest)
    book = coordinator.Book(
        out,
        requests,
        prompts,
        manifest,
        build.read(out / "pending.json") if (out / "pending.json").exists() else [],
    )
    keys = book.missing()
    require(all(i + 1 in queued for i, _ in keys), f"{slug}: unexpected work in queue")
    if not (ROOT / "runtime.json").exists():
        require(
            set(keys) == {(i - 1, t) for i in queued for t in targets},
            f"{slug}: unexpected staged translation on a missing page",
        )
    estimate = 0
    for batch_keys, data in coordinator.batches(book, keys, 0):
        for (i, lang), line in zip(batch_keys, data.splitlines(), strict=True):
            row = json.loads(line)
            require(
                row["custom_id"] == f"{i}:{lang}"
                and row["url"] == "/v1/responses"
                and row["method"] == "POST"
                and row["body"]["model"] == manifest["model"]
                and row["body"]["instructions"] == prompts[lang].strip()
                and row["body"]["text"]["format"]["strict"],
                f"{slug}: unexpected request",
            )
        estimate += coordinator.estimated_tokens(len(data))
    old_sections = {p["section_key"] for p in build.read(base / "layout.json")["pages"]}
    new_sections = {p["section_key"] for p in layout["pages"]}
    require(
        old_sections <= new_sections <= layout["sections"].keys(),
        f"{slug}: inconsistent sections",
    )
    stats = dict(
        additional_sections=len(new_sections - old_sections),
        targets=targets,
        book=slug,
        editions=1 + len(targets),
        pages=len(requests),
        copied=len(old),
        reconstructed=len(changed) - len(queued),
        missing_pages=sorted(queued),
        missing_source_sentences=sum(len(slots(artifact(out, i, src))) for i in queued),
        translation_requests=len(keys),
        estimated_input_tokens=estimate,
    )
    return book, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "run"])
    args = parser.parse_args()
    ledger = build.read(RELEASE / "epub-section-reuse-map.json")
    specs = [
        dict(id=r["id"], file=r["input_path"], source=r["source"], targets=r["targets"])
        for r in build.read(RELEASE / "release-selection.json")
        if r["id"] in ledger
    ]
    require(len(specs) == len(ledger) == 18, "Unexpected release selection")
    started = time.monotonic()
    with ExitStack() as stack:
        book_lock(stack, ROOT)
        write_identity(ROOT / "selection.json", specs)
        books = []
        rows = []
        for spec in specs:
            book, row = plan_book(spec, ledger[spec["id"]], stack)
            if row["missing_pages"] and not (book.out / "complete.json").exists():
                books.append(book)
            rows.append(row)
            print(
                f"{book.out.name}: {row['translation_requests']} translation requests",
                flush=True,
            )
        totals = {
            key: sum(r[key] for r in rows)
            for key in (
                "additional_sections",
                "editions",
                "pages",
                "copied",
                "reconstructed",
                "missing_source_sentences",
                "translation_requests",
                "estimated_input_tokens",
            )
        }
        totals["missing_pages"] = sum(len(r["missing_pages"]) for r in rows)
        build.save(
            ROOT / "preflight.json",
            dict(model=build.luna_translation.MODEL, totals=totals, books=rows),
        )
        print(totals, flush=True)
        if args.action == "run" and books:
            api, worker, evidence = providers(RELEASE)
            evidence["canary"] = paid_canary(worker, evidence["worker"])
            build.save(ROOT / "runtime.json", evidence)
            for book in books:
                write_identity(book.out / "alignment-worker.json", evidence["worker"])
            coordinator.run(
                books,
                api,
                lambda req: score_with(worker, req),
                4,
                18_000_000,
                started=started,
                keep_holds=True,
                verify_artifacts=validate_reader_files,
            )


if __name__ == "__main__":
    main()
