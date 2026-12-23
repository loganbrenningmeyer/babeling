"""Collect reserved batches, repair and review each translation. Optionally refill the fixed plan. Never publishes."""

import argparse
import fcntl
import itertools
import json
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from types import SimpleNamespace

import catalog_eight as c
from build_catalog import review_reason
from catalog_translation_validation import review_provider
from openai import (
    APIConnectionError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
)
from repair_catalog import TranslationResponsePayload, retranslate

TRANSIENT = (APIConnectionError, InternalServerError, RateLimitError)


def page_key(row):
    (lang,) = row["targets"]
    return f"{row['book']}:{row['page']}:{lang}"


def destination(base, row):
    return (
        base
        / "editions"
        / row["book"]
        / "pages"
        / f"{row['page']:05}"
        / (row["targets"][0] + ".json")
    )


def partial(req, exc):
    paragraphs, issues = [], {}
    for p in req.paragraphs:
        sentences = []
        for s in p.sentences:
            k = f"p{p.par_id + 1}s{s.sent_id + 1}"
            if k in exc.missing:
                issues[p.par_id] = (
                    issues.get(p.par_id, "")
                    + f"{k}: Blank translation: restore this source slot.\n"
                )
            sentences.append(
                {
                    "sent_id": s.sent_id,
                    "target": "" if k in exc.missing else exc.draft[k],
                }
            )
        paragraphs.append({"par_id": p.par_id, "sentences": sentences})
    return TranslationResponsePayload(paragraphs=paragraphs), issues


def process(base, folder, row, draft, raw, following):
    key = page_key(row)
    src, tgt = row["src"], row["targets"][0]
    req = c.TranslationRequestPayload(paragraphs=row["paragraphs"])
    journal = folder / "checks" / c.digest(key.encode())
    calls = {}

    def cached(**kwargs):
        token = c.digest(c.encode(kwargs))
        receipt = journal / (token + ".json")
        if not receipt.exists():
            response = c.luna_translation.client().responses.create(**kwargs)
            c.save(
                receipt,
                {
                    "status": response.status,
                    "output_text": response.output_text,
                    "usage": response.usage.model_dump(),
                },
            )
        data = c.read(receipt)
        calls[token] = data["usage"]
        return SimpleNamespace(**data)

    def translate(request, prompt):
        answer = cached(**c.luna_translation.request_body(request, prompt))
        return c.luna_translation.decode(
            request,
            {
                "status": answer.status,
                "output": [
                    {"content": [{"type": "output_text", "text": answer.output_text}]}
                ],
            },
        )

    def record(number, editable, reason):
        c.save(
            journal / f"attempt-{number}.json",
            {"editable": sorted(editable), "reason": reason},
        )

    edition = None
    initial = {}
    token = review_provider.set(cached)
    try:
        if draft is not None:
            edition = TranslationResponsePayload.model_validate(draft)
        else:
            try:
                edition = c.luna_translation.decode(req, raw)
            except c.luna_translation.BlankTranslationSlots as exc:
                edition, initial = partial(req, exc)
            except c.luna_translation.InvalidTranslationPayload:
                # One standard retry for missing, malformed or expired page output.
                edition = translate(req, c.load_prompt("translate_keyed.txt", src, tgt))
        initial = initial or c.acceptance_errors(req, edition, src, tgt, following)
        issues = initial
        if issues:
            edition = retranslate(
                req,
                edition,
                issues,
                src,
                tgt,
                next_source=following,
                record_attempt=record,
                translate=translate,
            )
            issues = c.acceptance_errors(req, edition, src, tgt, following)
    except IndexError as exc:
        # Preserve the page for investigation without aborting unrelated reviews.
        print(time.ctime(), key, "held after indexing error", flush=True)
        traceback.print_exc()
        issues = {"review": f"IndexError during editorial review: {exc}"}
    except (ValueError, BadRequestError) as exc:
        issues = {"review": review_reason(exc) or type(exc).__name__}
    finally:
        review_provider.reset(token)
    payload = edition.model_dump() if edition is not None else None
    if issues:
        c.save(
            journal / "hold.json",
            {
                "key": key,
                "source": row,
                "draft": payload,
                "initial": initial,
                "issues": issues,
            },
        )
    else:
        target = destination(base, row)
        if target.exists() and c.read(target) != payload:
            raise RuntimeError("Existing edition differs: " + key)
        c.save(target, payload)
    return dict(
        checksum=c.digest(c.encode(payload)),
        issues=issues,
        initial=initial,
        recovered=draft is None,
        calls=len(calls),
        **{
            k: sum(v[k] for v in calls.values())
            for k in ("input_tokens", "output_tokens")
        },
    )


def finish(base, folder, following, pool):
    job = c.read(folder / "job.json")
    report = c.read(folder / "result.json")
    for filename, sha in [
        ("sources.json", job["sources"]),
        ("drafts.json", report["drafts_sha256"]),
    ]:
        if c.digest((folder / filename).read_bytes()) != sha:
            raise RuntimeError("Changed " + filename)
    rows = c.read(folder / "sources.json")
    drafts = c.read(folder / "drafts.json")
    raw = {}
    if report["held"] and (folder / "output.jsonl").exists():
        with (folder / "output.jsonl").open() as f:
            for line in f:
                item = json.loads(line)
                if item["custom_id"] in report["held"]:
                    raw[item["custom_id"]] = (item.get("response") or {}).get(
                        "body"
                    ) or {}
    path = folder / "review.json"
    decisions = c.read(path) if path.exists() else {}
    futures = {}
    if len(rows) != len(job["reserved"]) or {page_key(row) for row in rows} != set(
        job["reserved"]
    ):
        raise RuntimeError("Source inventory mismatch")
    for row in rows:
        key = page_key(row)
        entry = decisions.get(key)
        if entry and not entry["issues"]:
            if c.digest(c.encode(c.read(destination(base, row)))) != entry["checksum"]:
                raise RuntimeError("Changed approval: " + key)
            continue
        if entry and "calls" in entry:
            continue
        futures[
            pool.submit(
                process,
                base,
                folder,
                row,
                drafts.get(key),
                raw.get(key, {}),
                following.get((row["book"], row["page"]), ""),
            )
        ] = key
    failures = []
    for f in as_completed(futures):
        key = futures[f]
        try:
            decisions[key] = f.result()
        except TRANSIENT as exc:
            failures.append(key)
            print(key, type(exc).__name__, flush=True)
            continue
        c.save(path, decisions)
        if len(decisions) % 50 == 0:
            print(time.ctime(), job["id"], len(decisions), flush=True)
    if failures:
        return
    if set(decisions) != set(job["reserved"]):
        raise RuntimeError("Decision inventory mismatch")
    c.save(
        folder / "finished.json",
        {"id": job["id"], "checksum": c.digest(path.read_bytes())},
    )


def inventory(base, expected):
    found = set()
    jobs = []
    for path in sorted((base / "jobs").glob("*/job.json")):
        state = c.read(path)
        for key, fingerprint in state["reserved"].items():
            if key in found or expected.get(key) != fingerprint:
                raise RuntimeError("Invalid reservation " + key)
            found.add(key)
        if not state.get("id"):
            raise RuntimeError("Need reconciliation: " + state["file"])
        jobs.append(path.parent)
    return jobs, len(found)


def summary(base, folders, total):
    holds = {}
    counts = {
        "planned": total,
        "reserved": 0,
        "batch_completed": 0,
        "accepted": 0,
        "reviewed": 0,
        "repaired": 0,
        "held": 0,
        "standard_calls": 0,
    }
    batch = standard = 0
    jobs = {}
    for folder in folders:
        job = c.read(folder / "job.json")
        counts["reserved"] += len(job["reserved"])
        status = folder / "status.json"
        state = c.read(status) if status.exists() else {}
        jobs[job["id"]] = state.get("status", "submitted")
        counts["batch_completed"] += state.get("counts", {}).get("completed", 0)
        result = folder / "result.json"
        if result.exists():
            usage = c.read(result)["usage"]
            batch += usage["input_tokens"] * 0.05 + usage["output_tokens"] * 0.25
        path = folder / "review.json"
        if not path.exists():
            continue
        for key, d in c.read(path).items():
            counts["reviewed"] += 1
            counts["standard_calls"] += d.get("calls", 0)
            standard += d.get("input_tokens", 0) * 0.1 + d.get("output_tokens", 0) * 0.5
            if d["issues"]:
                holds[key] = {
                    "issues": d["issues"],
                    "file": str(
                        (
                            folder / "checks" / c.digest(key.encode()) / "hold.json"
                        ).relative_to(base)
                    ),
                }
            else:
                counts["accepted"] += 1
                if d.get("initial") or d.get("recovered"):
                    counts["repaired"] += 1
    counts["held"] = len(holds)
    complete = counts["reviewed"] == total and all(
        (f / "finished.json").exists() for f in folders
    )
    c.save(base / "holds.json", holds)
    c.save(
        base / "progress.json",
        dict(
            updated=time.ctime(),
            complete=complete,
            **counts,
            estimated_batch_usd=batch / 1e6,
            estimated_standard_usd=standard / 1e6,
            jobs=jobs,
        ),
    )
    print(time.ctime(), counts, "complete", complete, flush=True)
    return complete


def capacity_rejection(folder):
    errors = folder / "errors.json"
    if not errors.exists():
        return False
    report = c.read(folder / "result.json")
    causes = c.read(errors).get("data") or []
    return (
        report["status"] == "failed"
        and report["id"] == c.read(folder / "job.json")["id"]
        and bool(causes)
        and all(error.get("code") == "token_limit_exceeded" for error in causes)
        and not any(report["counts"].values())
        and not any(report["usage"].values())
        and not any(
            (folder / name).exists()
            for name in ["output.jsonl", "error.jsonl", "review.json"]
        )
    )


def retry_capacity(folder, api):
    if not capacity_rejection(folder):
        raise RuntimeError("Batch was not an empty capacity rejection")
    path = folder / "job.json"
    job = c.read(path)
    old = job["id"]
    remote = api.batches.retrieve(old)
    if (
        remote.status != "failed"
        or remote.input_file_id != job["file"]
        or remote.output_file_id
        or remote.error_file_id
        or not remote.errors
        or not remote.errors.data
        or any(e.code != "token_limit_exceeded" for e in remote.errors.data)
        or (remote.request_counts and any(remote.request_counts.model_dump().values()))
    ):
        raise RuntimeError("Provider status changed for " + old)
    if c.digest((folder / "requests.jsonl").read_bytes()) != folder.name:
        raise RuntimeError("Changed batch input")
    archive = folder / "rejected" / old
    c.save(archive / "job.json", job)
    job.pop("id")
    job.setdefault("capacity_rejections", []).append(old)
    c.save(path, job)
    for name in ("status.json", "errors.json", "result.json", "drafts.json"):
        (folder / name).replace(archive / name)
    # An ambiguous create must be reconciled by file ID before another attempt.
    new = c.submit_batch(api.with_options(max_retries=0), job["file"])
    job["id"] = new.id
    c.save(path, job)
    print(time.ctime(), "Capacity retry", old, new.id, flush=True)


def refill(base, expected, api):
    # Keep at most the original accepted volume in flight. One replacement at
    # a time until Luna validates it, including when several jobs finish at once.
    with (base / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        folders, n = inventory(base, expected)
        waiting = []
        active = 0
        for folder in folders:
            path = folder / "status.json"
            if not path.exists():
                return
            status = c.read(path)["status"]
            if status == "validating":
                return
            if status == "failed" and capacity_rejection(folder):
                waiting.append(folder)
            elif status not in ("completed", "expired", "cancelled", "failed"):
                active += len(c.read(folder / "job.json")["reserved"])
        # Leave room for concurrent dictionary work. These are local request
        # counts, not a measurement of the provider's shared token queue.
        ceiling = 5000 if base == c.PORTUGUESE else 33015
        if active > ceiling - 1000:
            return
        if waiting:
            oldest = min(waiting, key=lambda f: (f / "job.json").stat().st_mtime)
            if active + len(c.read(oldest / "job.json")["reserved"]) > ceiling:
                return
            if time.time() - (oldest / "job.json").stat().st_mtime >= 180:
                retry_capacity(oldest, api)
        elif n < len(expected):
            c.submit(base, base / "full", min(1000, ceiling - active, len(expected) - n))


def checked_plan(base, sha):
    info, rows = c.load_plan(base / "full")
    if (
        info["sha256"] != sha
        or info["model"] != c.luna_translation.MODEL
        or info["prompts"] != c.plan_prompts(rows)
    ):
        raise RuntimeError("Unexpected plan, model or instructions")
    expected = {
        f"{r['book']}:{r['page']}:{lang}": c.digest(
            c.encode(
                [
                    info["model"],
                    info["prompts"],
                    r["ref"]["sha256"],
                    r["paragraphs"],
                    lang,
                ]
            )
        )
        for r in rows
        for lang in r["targets"]
    }
    if len(expected) != info["requests"]:
        raise RuntimeError("Duplicate keys in plan")
    return rows, expected


def run(base, sha, submit_remaining=False):
    rows, expected = checked_plan(base, sha)
    following = {
        (a["book"], a["page"]): b["paragraphs"][0]["sentences"][0]["source"]
        for a, b in itertools.pairwise(rows)
        if a["book"] == b["book"]
    }
    del rows
    api = c.luna_translation.client()
    reviewing = None
    with (
        ThreadPoolExecutor(max_workers=8) as pool,
        ThreadPoolExecutor(max_workers=1) as coordinator,
    ):
        while True:
            if reviewing and reviewing.done():
                reviewing.result()
                reviewing = None
            with (base / "lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                folders, n = inventory(base, expected)
            ready = []
            for folder in folders:
                if (folder / "finished.json").exists():
                    if (
                        c.digest((folder / "review.json").read_bytes())
                        != c.read(folder / "finished.json")["checksum"]
                    ):
                        raise RuntimeError("Changed review " + str(folder))
                    continue
                try:
                    result = c.collect(folder, api)
                except TRANSIENT as exc:
                    print(time.ctime(), folder.name, type(exc).__name__, flush=True)
                    continue
                if result["status"] == "failed":
                    print("Provider rejected batch", result["id"], flush=True)
                # A cancelled batch keeps its finished rows. Review retries the rest.
                elif "held" in result:
                    ready.append(folder)
            if summary(base, folders, len(expected)):
                return
            if submit_remaining:
                try:
                    refill(base, expected, api)
                except TRANSIENT as exc:
                    print(time.ctime(), "Refill", type(exc).__name__, flush=True)
            if ready and reviewing is None:
                reviewing = coordinator.submit(finish, base, ready[0], following, pool)
            delay = 45 if n < len(expected) or reviewing else 120
            if reviewing:
                from concurrent.futures import wait

                wait([reviewing], timeout=delay)
            else:
                time.sleep(delay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-sha", required=True)
    parser.add_argument("--submit-remaining", action="store_true")
    parser.add_argument(
        "--portuguese",
        action="store_true",
        help="Use the isolated Portuguese ledger",
    )
    args = parser.parse_args()
    base = c.PORTUGUESE if args.portuguese else c.DEFAULT
    with (base / "finish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(base, args.plan_sha, args.submit_remaining)
