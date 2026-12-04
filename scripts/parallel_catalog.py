"""Prepare selected reader pairs offline, then build resumable bundles across books."""
import argparse
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
from dataclasses import dataclass
import fcntl
from itertools import islice
from pathlib import Path
import re
import time

import modal

from build_catalog import (
    LANGS, collect_batch, edition_path, luna_translation, prepare_book,
    read, save, submit_batch, translation_batch, align_pair, upload_batch,
)
from catalog_progress import CatalogProgress, elapsed
from api.schemas.align import ModelAlignment
from api.services.aligner import reader_alignment


@dataclass
class Book:
    out: Path
    requests: list
    prompts: dict
    manifest: dict
    pending: list

    def missing(self):
        submitted = {tuple(k) for job in self.pending for k in job["keys"]}
        return [(i, lang) for lang in self.prompts for i in range(len(self.requests))
                if (i, lang) not in submitted and not edition_path(self.out, i, lang).exists()]

    def checkpoint(self):
        save(self.out / "pending.json", self.pending)


def prepare(selection, inputs, output, locks, started):
    specs = read(selection)
    if not isinstance(specs, list) or not specs:
        raise ValueError("Select at least one book")
    seen = set()
    for item in specs:
        slug, src, targets = item["id"], item["source"], item["targets"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug) or slug in seen:
            raise ValueError(f"Duplicate or invalid book ID: {slug}")
        seen.add(slug)
        if (src not in LANGS or not isinstance(targets, list) or not targets or
                len(set(targets)) != len(targets) or src in targets or set(targets)-LANGS.keys()):
            raise ValueError(f"Invalid languages for {slug}")
        if not (inputs / item["file"]).is_file():
            raise FileNotFoundError(inputs / item["file"])
    books = []
    for number, item in enumerate(specs, 1):
        out = output / item["id"]
        out.mkdir(parents=True, exist_ok=True)
        lock = locks.enter_context((out / ".lock").open("a"))
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(f"[{elapsed(started)}] Preparing {number}/{len(specs)}  {item['id']}", flush=True)
        req, prompts, manifest = prepare_book(out, inputs/item["file"], item["source"], item["targets"])
        if manifest["model"] != luna_translation.MODEL:
            raise ValueError(f"{out}: expected a Luna bundle")
        pending = out / "pending.json"
        books.append(Book(out, req, prompts, manifest, read(pending) if pending.exists() else []))
    return books


def batches(book, keys, attempt):
    for start in range(0, len(keys), 100):
        subset = keys[start:start+100]
        data = translation_batch(book.requests, book.prompts, subset, attempt)
        # UTF-8 byte count including schema/envelope deliberately overestimates input tokens.
        yield subset, data


def align_book(book, pool, score, progress):
    def align_and_count(i, src, tgt):
        align_pair(book.out, i, src, tgt, score)
        progress.alignment_saved(book)

    jobs = ((i, src, tgt) for i in range(len(book.requests))
            for src, tgt in book.manifest["pairs"]
            if not edition_path(book.out, i, f"{src}-{tgt}").exists())
    # Keep at most one small window per book in the global pool.
    active = set()
    for i, src, tgt in jobs:
        active.add(pool.submit(align_and_count, i, src, tgt))
        if len(active) >= 8:
            done, active = wait(active, return_when=FIRST_COMPLETED)
            for future in done:
                future.result()
    for future in active:
        future.result()
    save(book.out / "complete.json", book.manifest)
    progress.book_finished(book)
    print(f"Completed {book.out.name}", flush=True)


def record_submission(book, job, record):
    if not any(p["name"] == job.id for p in book.pending):
        book.pending.append(dict(record, name=job.id))
        book.checkpoint()
    (book.out / "submitting.json").unlink()


def recover_submission(book, api):
    # The process can stop after OpenAI accepts a batch but before its ID is saved.
    path = book.out / "submitting.json"
    if path.exists():
        record = read(path)
        job = next((j for j in api.batches.list() if j.input_file_id == record["file_id"]), None)
        if job is None:
            job = submit_batch(api, record["file_id"])
        record_submission(book, job, record)


def run(books, api, score, workers, budget, poll_seconds=30, started=None):
    progress = CatalogProgress(books, started if started is not None else time.monotonic())
    with progress.display():
        _run(books, api, score, workers, budget, poll_seconds, progress)


def _run(books, api, score, workers, budget, poll_seconds, progress):
    # One coordinator owns every submission and ledger. Other threads only score pairs.
    for book in books:
        recover_submission(book, api)
    tracking = list(books)
    todo = {b.out: deque(b.missing()) for b in books}
    attempts = {b.out: 0 for b in books}
    alignments = []
    with ThreadPoolExecutor(workers) as pool, ThreadPoolExecutor(len(books)) as managers:
        while tracking:
            used = sum(job["queue_units"] for b in tracking for job in b.pending)
            for b in tracking.copy():
                for record in b.pending.copy():
                    job = api.batches.retrieve(record["name"])
                    if job.status not in ("completed", "failed", "expired", "cancelled"):
                        counts = getattr(job, "request_counts", None)
                        progress.batch_active(b, job.id, counts.completed if counts else 0, len(record["keys"]))
                        continue
                    collect_batch(api, job, record["keys"], b.requests, b.out)
                    progress.batch_collected(b, record)
                    b.pending.remove(record)
                    b.checkpoint()
                    used -= record["queue_units"]
                    if job.status != "completed":
                        raise RuntimeError(f"{job.id}: {job.status}; rerun to resume missing pages")
                if not todo[b.out] and not b.pending:
                    missing = b.missing()
                    if not missing:
                        alignments.append(managers.submit(align_book, b, pool, score, progress))
                        tracking.remove(b)
                        continue
                    attempts[b.out] += 1
                    if attempts[b.out] > 2:
                        raise RuntimeError(f"{b.out}: pages still invalid after two retries")
                    todo[b.out].extend(missing)
            # Round-robin chunks so a long title cannot occupy the entire first wave.
            while True:
                submitted = False
                for b in tracking:
                    keys = todo[b.out]
                    if not keys:
                        continue
                    subset = list(islice(keys, 100))
                    data = translation_batch(b.requests, b.prompts, subset, attempts[b.out])
                    if len(data) > budget:
                        raise ValueError("Queue budget is smaller than a single batch")
                    if used + len(data) > budget:
                        continue
                    record = dict(file_id=upload_batch(api, data), keys=subset, queue_units=len(data))
                    save(b.out / "submitting.json", record)
                    job = submit_batch(api, record["file_id"])
                    record_submission(b, job, record)
                    progress.batch_active(b, job.id, 0, len(subset))
                    print(f"Queued {b.out.name}: {job.id} ({len(subset)} page translations)", flush=True)
                    used += len(data)
                    for _ in subset:
                        keys.popleft()
                    submitted = True
                if not submitted:
                    break
            for future in alignments:
                if future.done():
                    future.result()
            if tracking:
                time.sleep(poll_seconds)
        for future in alignments:
            future.result()


def main():
    started = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, default=Path(__file__).with_name("launch_catalog.json"))
    parser.add_argument("--inputs", type=Path, default=Path("work/launch-inputs"))
    parser.add_argument("--output", type=Path, default=Path("work/launch-catalog"))
    parser.add_argument("--run", action="store_true", help="Submit paid batches and score on Modal")
    parser.add_argument("--modal-app", help="Versioned student deployment exposing AlignService.align")
    parser.add_argument("--modal-environment", default=None)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--queue-budget", type=int, default=18_000_000)
    args = parser.parse_args()
    if args.workers < 1 or args.queue_budget < 1 or (args.run and not args.modal_app):
        parser.error("Use positive limits; --run requires --modal-app")
    with ExitStack() as locks:
        books = prepare(args.selection, args.inputs, args.output, locks, started)
        total = 0
        for b in books:
            keys = b.missing()
            units = sum(len(data) for _, data in batches(b, keys, 0))
            total += units
            print(f"{b.out.name}: {len(b.requests)} pages, {len(b.prompts)} pairs, "
                  f"{len(keys)} unqueued translations", flush=True)
        pairs = sum(len(b.manifest["pairs"]) for b in books)
        page_pairs = sum(len(b.requests) * len(b.manifest["pairs"]) for b in books)
        print(f"[{elapsed(started)}] {len(books)} books, {pairs} pairs, {page_pairs:,} page-pairs", flush=True)
        print(f"Unqueued input estimate (byte upper bound): {total:,}", flush=True)
        if not args.run:
            progress = CatalogProgress(books, started)
            progress.console.print(progress.render())
            return
        environment = args.modal_environment or modal.config.config.get("environment") or "main"
        identity = {"app": args.modal_app, "environment": environment, "class": "AlignService"}
        for b in books:
            path = b.out / "alignment-worker.json"
            if path.exists() and read(path) != identity:
                parser.error(f"{b.out}: existing alignment deployment differs; choose a fresh output")
        worker = modal.Cls.from_name(args.modal_app, "AlignService", environment_name=environment)()
        worker.align.hydrate()  # Resolve the deployment before submitting paid translation work.
        for b in books:
            save(b.out / "alignment-worker.json", identity)
        def score(req):
            model = ModelAlignment.model_validate(worker.align.remote(req.model_dump()))
            return reader_alignment(req, model)
        run(books, luna_translation.client(), score, args.workers, args.queue_budget, started=started)


if __name__ == "__main__":
    main()
