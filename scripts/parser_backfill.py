"""Reconcile the December catalog into independent, resumable, five-language bundles."""

import argparse
from collections import Counter
from contextlib import ExitStack
import csv
from dataclasses import asdict
import json
from pathlib import Path
import shutil
import tempfile
import time
from unittest.mock import patch

import build_catalog as b
import parallel_catalog as parallel
import catalog_translation_validation as quality
import existing_catalog_backfill as old
from api.parsing.epub import EpubParser
from catalog_backfill_runtime import require, sha, providers, paid_canary, score_with
from epub_section_catalog_run import (
    assemble,
    artifact,
    book_lock,
    slots,
    ROOT as SECTIONS,
)
from recover_catalog_batches import CACHE, RUN
from repair_catalog import (
    TranslationResponsePayload as Edition,
    AlignResponse,
    source_request,
    pair_request,
    structurally_valid,
    retranslate,
)

BOOKS = RUN / "bundles"


class NeedsReview(Exception):
    pass


def remote_outputs():
    jobs = b.read(CACHE / "index.json")
    cancelled = {
        k
        for k, v in b.read(old.OUTPUT / "cancellation-status.json").items()
        if v == "cancelled"
    }
    require(
        {j["job"] for j in jobs} == cancelled, "Incomplete cancelled-batch inspection"
    )
    found = {}
    for job in jobs:
        if not job["output"]:
            require(not job["completed"], "Completed requests without output")
            continue
        inputs = {
            r["custom_id"]: r
            for line in (CACHE / f"{job['input']}.input.jsonl").read_text().splitlines()
            if (r := json.loads(line))
        }
        successes = 0
        for line in (CACHE / f"{job['output']}.output.jsonl").read_text().splitlines():
            row = json.loads(line)
            if (row.get("response") or {}).get("status_code") != 200:
                continue
            key = row["custom_id"]
            i, t = key.split(":")
            ident = (job["book"], int(i) + 1, t)
            require(
                ident not in found and key in inputs, f"Unexpected batch result {ident}"
            )
            found[ident] = (inputs[key], row["response"]["body"], job["job"])
            successes += 1
        require(successes == job["completed"], "Partial output count differs")
    return found


def fresh_layout(row, seed):
    layout = b.read(seed / "layout.json")
    doc = EpubParser().build_document(epub_bytes=Path(row["input_path"]).read_bytes())
    for new, saved in zip(
        doc.build_pages(max_chars=b.PAGE_CHARS), layout["pages"], strict=True
    ):
        # Display hints do not change the text layout used to validate catalog donors.
        blocks = [asdict(block) for block in new.blocks]
        require(
            new.section_key == saved["section_key"]
            and new.section_title == saved["section"]
            and [{k: v for k, v in b.items() if k != "display"} for b in blocks]
            == [{k: v for k, v in b.items() if k != "display"} for b in saved["blocks"]],
            f"{row['id']}: corrected layout mismatch",
        )
        saved["blocks"] = blocks
    layout["sections"] = b.epub_section_tree(doc)
    return layout


def stage(row, mapping, remote, runtime):
    slug, src = row["id"], row["source"]
    prod = Path(row["bundle"])
    donor = old.OUTPUT / "bundles" / slug
    seed = SECTIONS / "books" / slug if mapping else prod
    targets = [t for t in old.LANGUAGES if t != src]
    base = b.read(seed / "manifest.json")
    m = old.target_manifest(base, seed, targets)
    layout = fresh_layout(row, seed)
    if row["missing"]:
        require(
            b.read(donor / "manifest.json")
            == old.target_manifest(b.read(prod / "manifest.json"), prod, row["missing"])
            and b.read(donor / "alignment-worker.json") == runtime["worker"],
            f"{slug}: donor provenance mismatch",
        )
        for i in range(row["pages"]):
            require(
                artifact(prod, i + 1, src) == artifact(donor, i + 1, src),
                f"{slug}: cancelled source differs",
            )
    records = []
    dest = BOOKS / slug
    with tempfile.TemporaryDirectory(dir=BOOKS) as tmp:
        out = Path(tmp) / slug
        out.mkdir()
        b.save(out / "layout.json", layout)
        if (seed / "images").exists():
            shutil.copytree(seed / "images", out / "images")
        b.save(out / "manifest.json", m)
        sources = [
            Edition.model_validate(artifact(seed, n, src))
            for n in range(1, m["pages"] + 1)
        ]
        requests = [source_request(x) for x in sources]
        whole = (
            mapping["whole_corrected_to_released"]
            if mapping
            else {str(n): n for n in range(1, m["pages"] + 1)}
        )
        for i, original in enumerate(sources):
            n = i + 1
            b.save(b.edition_path(out, i, src), original.model_dump())
            prior = whole.get(str(n))
            ordered_locations = (
                []
                if prior
                else list(mapping["changed_corrected_to_released_slots"][str(n)])
            )
            for t in targets:
                existing = t in row["existing"]
                folder = prod if existing else donor
                locations = ordered_locations.copy()
                for title in (mapping or {}).get("validated_title_page_donors", []):
                    page, sid = title["new"]
                    if n != page:
                        continue
                    candidates = next(
                        r["candidates"]
                        for r in mapping["other_occurrence_candidates"]
                        if r["new"] == title["new"]
                    )
                    if all(
                        b.edition_path(folder, k - 1, t).exists() for k, _ in candidates
                    ):
                        wording = {
                            slots(artifact(folder, k, t))[j]["target"]
                            for k, j in candidates
                        }
                        if len(wording) == 1:
                            locations[sid] = title["donor"]
                record = dict(
                    book=slug,
                    source=src,
                    target=t,
                    page=n,
                    existing=existing,
                    origin="missing",
                    translation="missing",
                    alignment="missing",
                )
                records.append(record)
                ids = [prior] if prior else sorted({loc[0] for loc in locations if loc})
                held = [
                    p
                    for k in ids
                    if (
                        p := folder / ".translation-review" / f"{k:05}-{t}.json"
                    ).exists()
                ]
                if held:
                    b.save(
                        out / ".translation-review" / f"{n:05}-{t}.json",
                        dict(
                            reason="Unresolved donor editorial review",
                            donor_reviews=[str(p) for p in held],
                        ),
                    )
                    record["translation"] = "held"
                    continue
                target = links = None
                raw = remote.get((slug, prior, t))
                if prior:
                    require(
                        original.model_dump() == artifact(folder, prior, src),
                        f"{slug}/{n}: donor source differs",
                    )
                    if b.edition_path(folder, prior - 1, t).exists():
                        target = artifact(folder, prior, t)
                        links = artifact(folder, prior, f"{src}-{t}")
                    elif raw:
                        submitted, body, batch = raw
                        prompt = b.load_prompt("translate_keyed.txt", src, t)
                        require(
                            submitted["url"] == "/v1/responses"
                            and submitted["method"] == "POST"
                            and submitted["body"]
                            == b.luna_translation.request_body(requests[i], prompt)
                            and body["model"] == m["model"],
                            f"{batch}: request mismatch",
                        )
                        try:
                            target = b.luna_translation.decode(
                                requests[i], body
                            ).model_dump()
                        except b.luna_translation.InvalidTranslationPayload as exc:
                            record["reason"] = str(exc)
                            continue
                        record["batch"] = batch
                    else:
                        continue
                    record["origin"] = (
                        "partial_output"
                        if raw and not links
                        else ("production" if existing else "cancelled")
                    )
                else:
                    if existing and b.edition_path(seed, i, t).exists():
                        target = artifact(seed, n, t)
                        links = artifact(seed, n, f"{src}-{t}")
                    elif locations and all(
                        loc and b.edition_path(folder, loc[0] - 1, t).exists()
                        for loc in locations
                    ):
                        target, links = assemble(
                            original.model_dump(),
                            src,
                            t,
                            [(folder, *loc) for loc in locations],
                        )
                    else:
                        continue
                    record["origin"] = (
                        "reconstructed_production"
                        if existing
                        else "reconstructed_cancelled"
                    )
                target = Edition.model_validate(target)
                structural_issue = b.alignment_issue(requests[i], target)
                if structural_issue:
                    record["reason"] = structural_issue
                    record["donor_pages"] = ids
                    record["translation"] = "review"
                    b.save(
                        out / "donor-review" / f"{n:05}-{t}.json",
                        dict(
                            target=target.model_dump(),
                            links=None,
                            structural_issue=structural_issue,
                        ),
                    )
                    continue
                if links:
                    if not structurally_valid(
                        AlignResponse.model_validate(links),
                        pair_request({src: original, t: target}, (src, t)),
                    ):
                        record["reason"] = "Donor alignment indices failed validation"
                        links = None
                record["donor_pages"] = ids
                sparse = any(
                    (folder / ".pending-span-audit" / f"{k:05}-{src}-{t}.json").exists()
                    for k in ids
                )
                if sparse:
                    b.save(
                        out / ".pending-span-audit" / f"{n:05}-{src}-{t}.json",
                        dict(index=i),
                    )
                neighbor_changed = (
                    not prior
                    or (
                        whole.get(str(n + 1)) != prior + 1
                        and (n < m["pages"] or prior < row["pages"])
                    )
                    or (n > 1 and whole.get(str(n - 1)) != prior - 1)
                )
                checker = (
                    quality.acceptance_errors
                    if record["origin"] == "partial_output"
                    else quality.quotation_errors
                )
                if neighbor_changed or record["origin"] == "partial_output":
                    following = b.following_sentence(requests, i)
                    try:
                        with patch.object(
                            quality, "request_review", side_effect=NeedsReview
                        ):
                            issues = checker(
                                requests[i], target, src, t, next_source=following
                            )
                    except NeedsReview:
                        issues = True
                    if issues:
                        b.save(
                            out / "donor-review" / f"{n:05}-{t}.json",
                            dict(target=target.model_dump(), links=links),
                        )
                        record["translation"] = "review"
                        record["alignment"] = "review" if links else "missing"
                        continue
                b.save(b.edition_path(out, i, t), target.model_dump())
                record["translation"] = "ready"
                if links:
                    b.save(b.edition_path(out, i, f"{src}-{t}"), links)
                    record["alignment"] = "ready"
        b.save(out / "reuse.json", records)
        out.rename(dest)
    return records


def prepare():
    require(
        not (RUN / "launch.json").exists(),
        "Preparation snapshot is frozen after launch",
    )
    rows, _ = old.inventory()
    mapping = b.read(old.RELEASE / "epub-section-reuse-map.json")
    runtime = b.read(old.OUTPUT / "preflight.json")["runtime"]
    require(
        runtime["model"] == b.luna_translation.MODEL
        and runtime["prompt_sha256"] == sha(Path(runtime["prompt"]).read_bytes())
        and runtime["worker"] == b.read(old.OUTPUT / "worker-canary.json")["worker"],
        "Donor runtime mismatch",
    )
    remote = remote_outputs()
    BOOKS.mkdir(parents=True, exist_ok=True)
    report = []
    selection = []
    for row in rows:
        worker_file = Path(row["bundle"]) / "alignment-worker.json"
        if worker_file.exists():
            provenance = b.read(worker_file)
            require(
                provenance["app"] == runtime["worker"]["app"]
                and provenance["environment"] == "main",
                "Release worker differs",
            )
        slug = row["id"]
        receipt = BOOKS / slug / "reuse.json"
        records = (
            b.read(receipt)
            if receipt.exists()
            else stage(row, mapping.get(slug), remote, runtime)
        )
        directory = BOOKS / slug
        for record in records:
            n, t = record["page"], record["target"]
            require(
                b.edition_path(directory, n - 1, t).exists()
                == (record["translation"] == "ready")
                and b.edition_path(directory, n - 1, f"{row['source']}-{t}").exists()
                == (record["alignment"] == "ready")
                and (directory / "donor-review" / f"{n:05}-{t}.json").exists()
                == (record["translation"] == "review")
                and (directory / ".translation-review" / f"{n:05}-{t}.json").exists()
                == (record["translation"] == "held"),
                f"{slug}/{n}/{t}: staging files differ from reconciliation",
            )
        for t in [t for t in old.LANGUAGES if t != row["source"]]:
            group = [r for r in records if r["target"] == t]
            tally = Counter(r["origin"] for r in group if r["translation"] == "ready")
            report.append(
                dict(
                    book=slug,
                    title=row["title"],
                    source=row["source"],
                    target=t,
                    existing=t in row["existing"],
                    changed=slug in mapping,
                    pages=len(group),
                    **{
                        k: tally[k]
                        for k in (
                            "production",
                            "cancelled",
                            "reconstructed_production",
                            "reconstructed_cancelled",
                            "partial_output",
                        )
                    },
                    translate=sum(r["translation"] == "missing" for r in group),
                    align=sum(r["alignment"] == "missing" for r in group),
                    review=sum(r["translation"] == "review" for r in group),
                    conditional_align=sum(r["alignment"] == "review" for r in group),
                    held=sum(r["translation"] == "held" for r in group),
                )
            )
        selection.append(
            dict(
                id=slug,
                file=row["input_path"],
                source=row["source"],
                targets=[r["target"] for r in report if r["book"] == slug],
            )
        )
        print(slug, flush=True)
    b.save(RUN / "selection.json", selection)
    with (RUN / "reconciliation.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=report[0])
        writer.writeheader()
        writer.writerows(report)
    b.save(RUN / "reconciliation.json", report)
    require(
        len(report) == 200 and len(selection) == 50,
        "Incomplete corrected catalog inventory",
    )
    b.save(
        RUN / "reconciled.json",
        dict(
            selection=sha((RUN / "selection.json").read_bytes()),
            report=sha((RUN / "reconciliation.json").read_bytes()),
            revisions={r["id"]: old.revision(BOOKS / r["id"]) for r in rows},
            worker=runtime["worker"],
            prompt_sha256=runtime["prompt_sha256"],
        ),
    )


def launch(stack):
    snapshot = b.read(RUN / "reconciled.json")
    require(
        snapshot["selection"] == sha((RUN / "selection.json").read_bytes())
        and snapshot["report"] == sha((RUN / "reconciliation.json").read_bytes()),
        "Reconciliation changed",
    )
    require(
        all(
            (BOOKS / r["id"] / "reuse.json").exists()
            and (BOOKS / r["id"] / "manifest.json").exists()
            for r in b.read(RUN / "selection.json")
        ),
        "Missing staging bundle",
    )
    books = parallel.prepare(
        RUN / "selection.json",
        b.ROOT,
        BOOKS,
        stack,
        time.monotonic(),
        resume_prepared=True,
    )
    if not (RUN / "launch.json").exists():
        for book in books:
            require(
                snapshot["revisions"][book.out.name] == old.revision(book.out),
                f"{book.out}: staged page bytes differ from reconciliation",
            )
    live = old.live_catalog(b.read(old.OUTPUT / "missing-pairs.json"), old.RELEASE)
    require(live == b.read(old.OUTPUT / "preflight.json")["summary"]["production"], "Published release changed")
    api, worker, evidence = providers(old.RELEASE)
    require(
        evidence["worker"] == snapshot["worker"]
        and evidence["prompt_sha256"] == snapshot["prompt_sha256"],
        "Worker or prompt differs from preflight",
    )
    receipt = RUN / "worker-canary.json"
    if receipt.exists():
        canary = b.read(receipt)
        require(
            canary["worker"] == evidence["worker"]
            and canary["files"] == old.worker_files(evidence["worker"])
            and canary["reader_version"] == old.READER_ALIGNMENT_VERSION
            and canary["task"],
            "Saved canary differs",
        )
    else:
        b.save(receipt, paid_canary(worker, evidence["worker"]))
    b.save(RUN / "launch.json", evidence)
    for book in books:
        b.save(book.out / "alignment-worker.json", evidence["worker"])
        src = book.manifest["source"]
        for path in sorted((book.out / "donor-review").glob("*.json")):
            num, t = path.stem.split("-")
            i = int(num) - 1
            draft = b.read(path)
            target = Edition.model_validate(draft["target"])
            following = b.following_sentence(book.requests, i)
            try:
                issues = quality.acceptance_errors(
                    book.requests[i], target, src, t, following
                )
                if draft.get("structural_issue"):
                    issues = dict(issues) or {None: draft["structural_issue"]}
                if issues:
                    target = retranslate(
                        book.requests[i], target, issues, src, t, next_source=following
                    )
                    require(
                        not quality.acceptance_errors(
                            book.requests[i], target, src, t, following
                        ),
                        "Repaired donor needs editorial review",
                    )
                    draft["links"] = None
                require(
                    not b.alignment_issue(book.requests[i], target),
                    "Donor still has invalid sentence slots",
                )
                b.save(b.edition_path(book.out, i, t), target.model_dump())
                if draft["links"]:
                    b.save(b.edition_path(book.out, i, f"{src}-{t}"), draft["links"])
            except ValueError as exc:
                b.save(
                    book.out / ".translation-review" / path.name,
                    dict(reason=str(exc), draft=target.model_dump()),
                )
            path.unlink()
    parallel.run(
        books,
        api,
        lambda req: score_with(worker, req),
        4,
        old.QUEUE_TOKENS,
        keep_holds=True,
        verify_artifacts=old.validate_reader_files,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    args = parser.parse_args()
    with ExitStack() as stack:
        book_lock(stack, RUN)
        if args.action == "prepare":
            prepare()
        else:
            launch(stack)
