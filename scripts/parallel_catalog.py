"""Prepare selected reader pairs offline, then build resumable bundles across books."""
import argparse
from bisect import bisect_right
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
from dataclasses import dataclass
import fcntl
import hashlib
import json
from itertools import accumulate, groupby, islice
from pathlib import Path
import re
import time

import modal

from build_catalog import (
    BadRequestError, review_reason, LANGS, collect_batch, edition_path, finish_span_audit, following_sentence, luna_translation, prepare_book,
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


def resume_epub(out, epub, source, targets):
    """Use saved source requests only when the EPUB, prompts and request signature still match."""
    from build_catalog import PENDING_REPAIR, load_prompt, resume_build_repair
    from repair_catalog import TranslationResponsePayload, source_request
    manifest = read(out / "manifest.json")
    resume_build_repair(out)
    if (out / PENDING_REPAIR).exists() or manifest.get("source_file_sha256") != hashlib.sha256(epub.read_bytes()).hexdigest():
        raise ValueError(f"{out}: cannot resume changed or unverified EPUB")
    prompts = {lang: load_prompt("translate_keyed.txt", source, lang) for lang in targets}
    requests = [source_request(TranslationResponsePayload.model_validate(read(edition_path(out, i, source))))
                for i in range(manifest["pages"])]
    data = [source, luna_translation.MODEL, prompts, [r.model_dump() for r in requests]]
    if hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest() != manifest["signature"]:
        raise ValueError(f"{out}: saved requests or translation settings changed")
    return requests, prompts, manifest


def prepare(selection, inputs, output, locks, started, resume_prepared=False):
    specs = read(selection)
    if not isinstance(specs, list) or not specs:
        raise ValueError("Select at least one book")
    seen = set()
    paths = {}
    for item in specs:
        slug, src, targets = item["id"], item["source"], item["targets"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug) or slug in seen:
            raise ValueError(f"Duplicate or invalid book ID: {slug}")
        seen.add(slug)
        if (src not in LANGS or not isinstance(targets, list) or not targets or
                len(set(targets)) != len(targets) or src in targets or set(targets)-LANGS.keys()):
            raise ValueError(f"Invalid languages for {slug}")
        state = output / slug / "manifest.json"
        filename = item["file"]
        if state.exists() and "source_layout" not in read(state):
            filename = item.get("legacy_file", filename)
        elif Path(filename).suffix.lower() != ".epub" and not item.get("epub_unavailable_reason"):
            raise ValueError(f"{slug}: use an EPUB or record why one is unavailable")
        paths[slug] = inputs / filename
        if not paths[slug].is_file():
            raise FileNotFoundError(paths[slug])
    books = []
    for number, item in enumerate(specs, 1):
        out = output / item["id"]
        out.mkdir(parents=True, exist_ok=True)
        lock = locks.enter_context((out / ".lock").open("a"))
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(f"[{elapsed(started)}] Preparing {number}/{len(specs)}  {item['id']}", flush=True)
        prepare_fn = resume_epub if resume_prepared and (out / "manifest.json").is_file() else prepare_book
        req, prompts, manifest = prepare_fn(out, paths[item["id"]], item["source"], item["targets"])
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


def estimated_tokens(byte_count):
    # Pilot measured ~4.4 serialized UTF-8 bytes per billed input token.
    # Use 3 for headroom across the five catalog languages, including retries.
    return (byte_count + 2) // 3


def next_chunk(book, keys):
    attempt, group = next(groupby(islice(keys, 100), key=lambda item: item[1]))
    if attempt > 2:
        raise RuntimeError(f"{book.out}: pages still invalid after two retries")
    subset = [key for key, _ in group]
    data = translation_batch(book.requests, book.prompts, subset, attempt)
    ends = list(accumulate(map(len, data.splitlines(keepends=True))))
    return attempt, subset, data, ends


def queue_limit_error(error):
    code = error.get("code") if isinstance(error, dict) else getattr(error, "code", None)
    message = str(error).lower()
    return code in {"token_limit_exceeded", "enqueued_token_limit_exceeded"} or (
        "enqueued token limit" in message or "enqueued input token limit" in message
    )


def submit_record(book, api, record):
    try:
        job = submit_batch(api, record["file_id"])
    except Exception as exc:
        if not queue_limit_error(exc):
            raise  # Ambiguous acceptance: retain the file ID for reconciliation.
        (book.out / "submitting.json").unlink()
        return None
    record_submission(book, job, record)
    return job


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
            return submit_record(book, api, record) is None
        record_submission(book, job, record)
    return False


def run(books, api, score, workers, budget, poll_seconds=30, started=None, units=estimated_tokens,
        keep_holds=False, verify_artifacts=None, before_submit=None, reserve_tokens=None):
    progress = CatalogProgress(books, started if started is not None else time.monotonic())
    with progress.display():
        _run(books, api, score, workers, budget, poll_seconds, progress, units, keep_holds, verify_artifacts, before_submit, reserve_tokens)


def _run(books, api, score, workers, budget, poll_seconds, progress, units, keep_holds, verify_artifacts, before_submit, reserve_tokens):
    # Keep queue_units in bytes on disk so old ledgers and explicit byte caps still work.
    blocked_until = 0
    probe_needed = False
    probe_id = None
    delay = poll_seconds
    retries = {}
    todo = {}
    needs_review = {}
    for b in books:
        if recover_submission(b, api):
            probe_needed = True
            blocked_until = time.monotonic() + delay
        path = b.out / "translation-retries.json"
        retries[b.out] = read(path) if path.exists() else {}
        held = set()
        if keep_holds:
            book_hold = b.out / ".book-review.json"
            if book_hold.exists():
                needs_review[b.out] = [("final review", read(book_hold)["reason"])]
            for path in (b.out / ".translation-review").glob("*.json"):
                number, lang = path.stem.split("-")
                held.add((int(number)-1, lang))
                needs_review.setdefault(b.out, []).append((int(number), lang))
        todo[b.out] = deque((key, retries[b.out].get(f"{key[0]}:{key[1]}", 0))
                            for key in b.missing() if key not in held)
        if b.out in needs_review or not progress.books[b.out].complete or any((b.out / ".pending-span-audit").glob("*.json")):
            (b.out / "complete.json").unlink(missing_ok=True)
            progress.books[b.out].complete = False

    candidates = {}
    with ExitStack() as workers_scope:
        pool = ThreadPoolExecutor(workers)
        workers_scope.callback(pool.shutdown, wait=True, cancel_futures=True)
        active = {b.out: {} for b in books}

        def align_ready(b, pages):
            jobs = active[b.out]
            for i in pages:
                for src, tgt in b.manifest["pairs"]:
                    key = (i, src, tgt)
                    if key in jobs or edition_path(b.out, i, f"{src}-{tgt}").exists():
                        continue
                    if all(edition_path(b.out, i, lang).exists() for lang in (src, tgt)):
                        jobs[key] = pool.submit(align_and_count, b, i, src, tgt)

        def align_and_count(b, i, src, tgt):
            progress.alignment_started(b)
            try:
                align_pair(b.out, i, src, tgt, score)
                progress.alignment_saved(b)
                (b.out / ".alignment-review" / f"{i+1:05}-{src}-{tgt}.json").unlink(missing_ok=True)
            finally:
                progress.alignment_ended(b)

        tracking = list(books)
        for b in books:
            align_ready(b, range(len(b.requests)))
        while tracking:
            used = sum(units(r["queue_units"]) for b in tracking for r in b.pending)
            released = False
            limited = False
            for b in tracking.copy():
                for record in b.pending.copy():
                    job = api.batches.retrieve(record["name"])
                    if job.id == probe_id and job.status != "validating":
                        probe_id = None
                        probe_needed = False
                    if job.status not in ("completed", "failed", "expired", "cancelled"):
                        counts = getattr(job, "request_counts", None)
                        progress.batch_active(b, job.id, counts.completed if counts else 0, len(record["keys"]), polled=True)
                        continue
                    errors = getattr(getattr(job, "errors", None), "data", None) or []
                    rejected = job.status == "failed" and any(queue_limit_error(e) for e in errors)
                    progress.batch_collecting(b, job.id)
                    held = collect_batch(api, job, record["keys"], b.requests, b.out,
                                         on_page=lambda event, i, lang: progress.page_event(b, event, i, lang),
                                         keep_holds=keep_holds)
                    progress.phase(b, "")
                    if held:
                        needs_review.setdefault(b.out, []).extend((i+1, lang) for i, lang in held)
                    progress.batch_collected(b, record)
                    if job.status == "completed" or rejected:
                        attempt = record.get("attempt", 0) + (0 if rejected else 1)
                        missing = [(i, lang) for i, lang in record["keys"]
                                   if (i, lang) not in held and not edition_path(b.out, i, lang).exists()]
                        if missing:
                            for i, lang in missing:
                                retries[b.out][f"{i}:{lang}"] = attempt
                            save(b.out / "translation-retries.json", retries[b.out])
                            candidates.pop(b.out, None)
                            todo[b.out].extendleft((key, attempt) for key in reversed(missing))
                        limited |= rejected
                        released |= not rejected
                    b.pending.remove(record)
                    b.checkpoint()
                    used -= units(record["queue_units"])
                    if job.status != "completed" and not rejected:
                        raise RuntimeError(f"{job.id}: {job.status}; rerun to resume missing pages")
                    align_ready(b, sorted({i for i, _ in record["keys"]}))
                jobs = active[b.out]
                for key in list(jobs):
                    if jobs[key].done():
                        try:
                            jobs.pop(key).result()
                        except ValueError as exc:
                            # Never turn deployment or model identity failures into page holds.
                            if not keep_holds or str(exc) not in ("Invalid sentence partition", "Pilot worker: no sentence slots"):
                                raise
                            i, src, tgt = key
                            marker = b.out / ".alignment-review" / f"{i+1:05}-{src}-{tgt}.json"
                            save(marker, {"reason": str(exc)})
                            needs_review.setdefault(b.out, []).append((i+1, src, tgt, str(exc)))
                            print(f"{b.out.name}: held alignment page {i+1} {src}-{tgt}: {exc}", flush=True)
                if not jobs and not todo[b.out] and not b.pending:
                    if b.out in needs_review:
                        progress.phase(b, "Held")
                        tracking.remove(b)
                        continue
                    expected = len(b.requests) * len(b.manifest["pairs"])
                    if progress.books[b.out].aligned != expected:
                        raise RuntimeError(f"{b.out}: missing editions or alignments at completion")
                    try:
                        progress.phase(b, "Reviewing")
                        finish_span_audit(b.out, b.manifest, score)
                        if verify_artifacts:
                            verify_artifacts(b.out, b.manifest)
                    except (ValueError, BadRequestError) as exc:
                        reason = review_reason(exc)
                        (b.out / "complete.json").unlink(missing_ok=True)
                        if keep_holds:
                            save(b.out / ".book-review.json", {"reason": reason, "signature": b.manifest["signature"]})
                        progress.books[b.out].complete = False
                        progress.phase(b, "Held")
                        needs_review.setdefault(b.out, []).append(("alignment review", reason))
                        print(f"{b.out.name} needs final alignment review: {exc}", flush=True)
                        tracking.remove(b)
                        continue
                    save(b.out / "complete.json", b.manifest)
                    progress.book_finished(b)
                    print(f"Completed {b.out.name}", flush=True)
                    tracking.remove(b)

            if released:
                blocked_until = 0
                delay = poll_seconds
            if reserve_tokens and any(todo[b.out] for b in tracking):
                reserved = reserve_tokens()
                print(f"Shared queue: {reserved:,} reserved for first run, {used:,} pending here, "
                      f"{max(0, budget - used - reserved):,} available", flush=True)
                used += reserved
            while not limited and probe_id is None and time.monotonic() >= blocked_until:
                submitted = False
                for b in tracking:
                    keys = todo[b.out]
                    if not keys or used >= budget:
                        continue
                    if keys[0][1] > 2:
                        from repair_catalog import retranslate
                        (i, lang), _ = keys.popleft()
                        progress.page_event(b, "Repairing", i, lang)
                        try:
                            draft = retranslate(b.requests[i], None, {None:
                                "Translate each sentence only once. Keep punctuation-only slots nonblank."},
                                b.manifest["source"], lang, next_source=following_sentence(b.requests, i))
                            if keep_holds:
                                from build_catalog import acceptance_errors
                                findings = acceptance_errors(b.requests[i], draft, b.manifest["source"], lang,
                                                             following_sentence(b.requests, i))
                                if findings:
                                    raise ValueError(f"Full page still has findings after repair: {findings}")
                        except (ValueError, BadRequestError) as exc:
                            reason = review_reason(exc)
                            needs_review.setdefault(b.out, []).append((i+1, lang))
                            if keep_holds:
                                save(b.out / ".translation-review" / f"{i+1:05}-{lang}.json", {"reason": reason})
                            print(f"{b.out.name} page {i+1} ({lang}) needs review: {exc}", flush=True)
                        else:
                            save(edition_path(b.out, i, lang), draft.model_dump())
                            progress.batch_collected(b, {"keys": [(i, lang)], "name": "repair"})
                            align_ready(b, [i])
                        progress.phase(b, "")
                        submitted = True
                        continue
                    if b.out not in candidates:
                        candidates[b.out] = next_chunk(b, keys)
                    attempt, subset, data, ends = candidates[b.out]
                    count = bisect_right(ends, budget - used, key=units)
                    if not count:
                        if units(ends[0]) > budget:
                            raise ValueError(f"{b.out}: one translation exceeds the queue budget")
                        continue
                    subset = subset[:count]
                    data = data[:ends[count - 1]]
                    size = units(len(data))
                    if before_submit:
                        before_submit()
                    record = dict(file_id=upload_batch(api, data), keys=subset,
                                  queue_units=len(data), attempt=attempt)
                    save(b.out / "submitting.json", record)
                    job = submit_record(b, api, record)
                    if job is None:
                        limited = True
                        break
                    progress.batch_active(b, job.id, 0, len(subset))
                    print(f"Queued {b.out.name}: {job.id} ({len(subset)} page translations)", flush=True)
                    candidates.pop(b.out)
                    used += size
                    for _ in subset:
                        keys.popleft()
                    submitted = True
                    if probe_needed:
                        probe_id = job.id
                        break
                if not submitted:
                    break
            if limited:
                probe_needed = True
                blocked_until = time.monotonic() + delay
                print(f"OpenAI queue full, polling accepted work; retry in {delay}s or on completion.", flush=True)
                delay = min(delay * 2, 900)
            if tracking:
                if any(b.pending or todo[b.out] for b in tracking):
                    time.sleep(poll_seconds)
                else:
                    wait([f for b in tracking for f in active[b.out].values()], return_when=FIRST_COMPLETED)
    if needs_review:
        raise RuntimeError(f"Remaining pages need translation review: {needs_review}")


def main():
    started = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, default=Path(__file__).with_name("launch_catalog.json"))
    parser.add_argument("--inputs", type=Path, default=Path("work/launch-inputs"))
    parser.add_argument("--output", type=Path, default=Path("work/launch-catalog"))
    parser.add_argument("--resume-prepared", action="store_true", help="Verify and reuse saved EPUB source requests")
    parser.add_argument("--run", action="store_true", help="Submit paid batches and score on Modal")
    parser.add_argument("--modal-app", help="Versioned student deployment exposing AlignService.align")
    parser.add_argument("--modal-environment", default=None)
    parser.add_argument("--workers", type=int, default=4)
    limits = parser.add_mutually_exclusive_group()
    limits.add_argument("--queue-tokens", type=int, default=18_000_000, help="Estimated pending input tokens")
    limits.add_argument("--queue-budget", type=int, help="Legacy queue cap in serialized UTF-8 bytes")
    args = parser.parse_args()
    byte_mode = args.queue_budget is not None
    budget = args.queue_budget if byte_mode else args.queue_tokens
    units_for = int if byte_mode else estimated_tokens
    if args.workers < 1 or budget < 1 or (args.run and not args.modal_app):
        parser.error("Use positive limits; --run requires --modal-app")
    with ExitStack() as locks:
        books = prepare(args.selection, args.inputs, args.output, locks, started, args.resume_prepared)
        total = 0
        for b in books:
            keys = b.missing()
            units = sum(units_for(len(data)) for _, data in batches(b, keys, 0))
            total += units
            print(f"{b.out.name}: {len(b.requests)} pages, {len(b.prompts)} pairs, "
                  f"{len(keys)} unqueued translations", flush=True)
        pairs = sum(len(b.manifest["pairs"]) for b in books)
        page_pairs = sum(len(b.requests) * len(b.manifest["pairs"]) for b in books)
        print(f"[{elapsed(started)}] {len(books)} books, {pairs} pairs, {page_pairs:,} page-pairs", flush=True)
        print(f"Unqueued {'bytes' if byte_mode else 'estimated input tokens'}: {total:,}; queue cap: {budget:,}", flush=True)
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
        run(books, luna_translation.client(), score, args.workers, budget, started=started, units=units_for)


if __name__ == "__main__":
    main()
