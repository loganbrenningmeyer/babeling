"""Prepare, build or stage only the missing pairs of the December 6 catalog release."""
import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time

import build_catalog as build
from catalog_backfill_runtime import READER_ALIGNMENT_VERSION, live_catalog, paid_canary, providers, require, score_with, sha, worker_files
from catalog_progress import CatalogProgress
import parallel_catalog as coordinator
from repair_catalog import AlignResponse, TranslationResponsePayload, alignment_issue, pair_request, source_request, structurally_valid

ROOT = build.ROOT
RELEASE = ROOT / "work/catalog-translation-audit/full-50-nFpApL/six-book-release"
OUTPUT = ROOT / "work/catalog-existing-backfill"
LANGUAGES = ("en", "es", "fr", "de", "it")
QUEUE_TOKENS = 18_000_000


def revision(folder):
    digest = hashlib.sha256()
    for path in sorted((folder / "pages").glob("*/*.json")):
        digest.update(path.relative_to(folder).as_posix().encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def completed(folder):
    m = build.read(folder / "manifest.json")
    require(build.read(folder / "complete.json") == m, f"{folder}: completion mismatch")
    require(not (folder / build.PENDING_REPAIR).exists() and not (folder / ".book-review.json").exists()
            and not any((folder / ".pending-span-audit").glob("*.json"))
            and not any((folder / ".translation-review").glob("*.json")), f"{folder}: unresolved review")
    require(not (folder / "submitting.json").exists() and
            not ((folder / "pending.json").exists() and build.read(folder / "pending.json")), f"{folder}: outstanding batch")
    return m


def inventory():
    rows = []
    for entry in build.read(RELEASE / "release-selection.json"):
        folder = ROOT / entry["bundle"]
        m = completed(folder)
        src, old = entry["source"], entry["targets"]
        require(m["source"] == src and m["pairs"] == [[src, t] for t in old] and
                set(m["languages"]) == {src, *old}, f"{folder}: release pair mismatch")
        require(revision(folder) == entry["edition_revision"], f"{folder}: released bytes changed")
        epub_hash = sha((ROOT / entry["input_path"]).read_bytes())
        layout = build.read(folder / "layout.json")
        require(epub_hash == m["source_file_sha256"] == layout["sha256"], f"{folder}: EPUB mismatch")
        require([n for p in layout["pages"] for n in p["catalog_pages"]] == list(range(1, m["pages"]+1)),
                f"{folder}: page order differs")
        missing = [lang for lang in LANGUAGES if lang != src and lang not in old]
        rows.append(dict(id=entry["id"], title=entry["title"], bundle=entry["bundle"], input_path=entry["input_path"],
                         edition_revision=entry["edition_revision"], source=src, pages=m["pages"], existing=old,
                         missing=missing, page_translations=m["pages"]*len(missing), epub_sha256=epub_hash))
    summary = dict(titles=len(rows), affected=sum(bool(r["missing"]) for r in rows),
                   existing=sum(len(r["existing"]) for r in rows), missing=sum(len(r["missing"]) for r in rows),
                   page_translations=sum(r["page_translations"] for r in rows))
    require(summary == dict(titles=50, affected=41, existing=84, missing=116, page_translations=29668),
            f"Unexpected release totals: {summary}")
    return rows, dict(**summary, unchanged=summary["titles"]-summary["affected"],
                      final_pairs=summary["existing"]+summary["missing"], page_alignments=summary["page_translations"])


def target_manifest(base, folder, targets):
    src = base["source"]
    prompts = {lang: build.load_prompt("translate_keyed.txt", src, lang) for lang in targets}
    requests = [source_request(TranslationResponsePayload.model_validate(build.read(build.edition_path(folder, i, src))))
                for i in range(base["pages"])]
    data = [src, build.luna_translation.MODEL, prompts, [r.model_dump() for r in requests]]
    return {**base, "signature": sha(json.dumps(data, ensure_ascii=False).encode()),
            "model": build.luna_translation.MODEL, "languages": [src, *targets], "pairs": [[src, t] for t in targets]}


def copy_layout(folder, out):
    shutil.copyfile(folder / "layout.json", out / "layout.json")
    if (folder / "images").is_dir():
        shutil.copytree(folder / "images", out / "images")


def seed(row, parent):
    folder, out = ROOT / row["bundle"], parent / row["id"]
    src = row["source"]
    m = target_manifest(build.read(folder / "manifest.json"), folder, row["missing"])
    if out.exists():
        require(build.read(out / "manifest.json") == m, f"{out}: prepared build settings differ")
        require((out / "layout.json").read_bytes() == (folder / "layout.json").read_bytes(), f"{out}: layout differs")
        for i in range(m["pages"]):
            require(build.edition_path(out,i,src).read_bytes() == build.edition_path(folder,i,src).read_bytes(),
                    f"{out}: source page {i+1} differs")
        return
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        stage = Path(temp) / row["id"]
        stage.mkdir()
        copy_layout(folder, stage)
        for i in range(m["pages"]):
            path = build.edition_path(stage, i, src)
            path.parent.mkdir(parents=True)
            shutil.copyfile(build.edition_path(folder, i, src), path)
        build.save(stage / "manifest.json", m)
        stage.rename(out)


def validate_reader_files(folder, manifest, *, pages=None):
    src = manifest["source"]
    for i in range(manifest["pages"]) if pages is None else pages:
        original = TranslationResponsePayload.model_validate(build.read(build.edition_path(folder, i, src)))
        request = source_request(original)
        for _, tgt in manifest["pairs"]:
            target = TranslationResponsePayload.model_validate(build.read(build.edition_path(folder, i, tgt)))
            alignment = AlignResponse.model_validate(build.read(build.edition_path(folder, i, f"{src}-{tgt}")))
            require(not alignment_issue(request, target) and structurally_valid(
                alignment, pair_request({src: original, tgt: target}, (src, tgt))
            ), f"{folder.name} page {i+1} {tgt}: invalid reader edition")


def merge(row, delta, dest):
    """Construct a fresh complete edition; expose it only after all byte and schema checks."""
    base = ROOT / row["bundle"]
    old, added = completed(base), completed(delta)
    src = row["source"]
    require(revision(base) == row["edition_revision"], "Released page revision changed")
    require(added == target_manifest(old, base, row["missing"]), "Delta manifest mismatch")
    require(old["pairs"] == [[src, t] for t in row["existing"]], "Published pairs mismatch")
    targets = [t for t in LANGUAGES if t != src]
    require(set(row["existing"]).isdisjoint(row["missing"]) and set(row["existing"] + row["missing"]) == set(targets),
            "Missing or overlapping targets")
    require(not dest.exists(), f"Staging destination exists: {dest}")
    require((delta/"layout.json").read_bytes() == (base/"layout.json").read_bytes(), "Delta layout changed")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp) / row["id"]
        stage.mkdir()
        copy_layout(base, stage)
        for i in range(old["pages"]):
            require(build.edition_path(base,i,src).read_bytes() == build.edition_path(delta,i,src).read_bytes(),
                    f"Source mismatch on page {i+1}")
            directory = build.edition_path(stage,i,src).parent
            directory.mkdir(parents=True)
            shutil.copyfile(build.edition_path(base,i,src), build.edition_path(stage,i,src))
            for t in targets:
                folder = delta if t in row["missing"] else base
                for key in (t, f"{src}-{t}"):
                    shutil.copyfile(build.edition_path(folder,i,key), build.edition_path(stage,i,key))
        m = target_manifest(old, stage, targets)
        validate_reader_files(stage, m)
        build.save(stage / "manifest.json", m)
        build.save(stage / "complete.json", m)
        digest = revision(stage)
        build.save(stage / "merge-provenance.json", dict(edition_revision=digest, published_revision=row["edition_revision"],
                   delta_revision=revision(delta), retained=row["existing"], added=row["missing"]))
        stage.rename(dest)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "canary", "run", "merge"))
    parser.add_argument("--book", help="Stage this completed book under staged/ (merge only)")
    args = parser.parse_args()
    if (args.action == "merge") != bool(args.book):
        parser.error("Use --book only with merge")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        execute(args)


def execute(args):
    print("Checking the December 6 release files", flush=True)
    rows, summary = inventory()
    work = [r for r in rows if r["missing"]]
    parent = OUTPUT / "bundles"
    if args.action == "merge":
        row = next(r for r in work if r["id"] == args.book)
        require(build.read(parent / args.book / "alignment-worker.json") ==
                build.read(OUTPUT / "worker-canary.json")["worker"], "Missing or mismatched student provenance")
        print(merge(row, parent / args.book, OUTPUT / "staged" / args.book))
        return
    print("Checking live catalog mappings, edition hashes and page digests read-only", flush=True)
    live = live_catalog(rows, RELEASE)
    verified = build.read(RELEASE / "production/verification.json")
    require(all(v == verified[k] for k,v in live.items()), "Release verification totals differ")
    api, worker, evidence = providers(RELEASE)
    selection = []
    for row in work:
        seed(row, parent)
        selection.append(dict(id=row["id"], source=row["source"], targets=row["missing"], file=row["input_path"]))
    build.save(OUTPUT / "missing-pairs.json", rows)
    selector = OUTPUT / "selection.json"
    build.save(selector, selection)
    started = time.monotonic()
    with ExitStack() as locks:
        books = coordinator.prepare(selector, ROOT, parent, locks, started, resume_prepared=True)
        for book in books:
            for lang, prompt in book.prompts.items():
                sample = json.loads(build.translation_batch(book.requests, book.prompts, [(0, lang)], 0))
                require(sample["url"] == "/v1/responses" and sample["method"] == "POST"
                        and sample["body"]["model"] == "gpt-6-luna" and sample["body"]["instructions"] == prompt.strip()
                        and sample["body"]["text"]["format"]["strict"], f"{book.out}: unexpected Batch request")
        tokens = sum(coordinator.estimated_tokens(len(data)) for book in books
                     for _, data in coordinator.batches(book, book.missing(), 0))
        summary.update(unqueued_estimated_input_tokens=tokens, queue_cap=QUEUE_TOKENS, production=live)
        print(json.dumps(summary, indent=2), flush=True)
        build.save(OUTPUT / "preflight.json", dict(summary=summary, runtime=evidence,
                   serialized_book_targets_checked=sum(len(book.prompts) for book in books),
                   production_edition_content_digests_checked=live.get("editions")))
        if args.action == "preflight":
            progress = CatalogProgress(books, started)
            progress.console.print(progress.render())
            return
        for book in books:
            path = book.out / "alignment-worker.json"
            require(not path.exists() or build.read(path) == evidence["worker"], f"Worker identity changed: {path}")
        receipt_path = OUTPUT / "worker-canary.json"
        if receipt_path.exists():
            receipt = build.read(receipt_path)
            require(receipt["worker"] == evidence["worker"] and receipt["files"] == worker_files(evidence["worker"])
                    and receipt["reader_version"] == READER_ALIGNMENT_VERSION and receipt["task"],
                    "Saved student canary differs from current deployment or reader")
            print("Reusing verified student canary for the pinned deployment", flush=True)
        else:
            print("Checking live student weights and reader response before Batch submission", flush=True)
            build.save(receipt_path, paid_canary(worker, evidence["worker"]))
        if args.action == "canary":
            print("Student verification passed; saved receipt for the paid run", flush=True)
            return
        for book in books:
            build.save(book.out / "alignment-worker.json", evidence["worker"])
        coordinator.run(books, api, lambda req: score_with(worker, req), 4, QUEUE_TOKENS, started=started,
                        keep_holds=True, verify_artifacts=validate_reader_files)


if __name__ == "__main__":
    main()
