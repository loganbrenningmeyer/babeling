"""Freeze an offline expansion plan with read-only provider checks. Only run spends."""
import argparse
from collections import Counter
from contextlib import ExitStack
import fcntl
from itertools import combinations
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock
import time

import build_catalog as build
import catalog_pilot as pilot
import catalog_backfill_runtime as runtime
from catalog_backfill_runtime import require, sha
from existing_catalog_backfill import RELEASE, LANGUAGES, QUEUE_TOKENS
import parallel_catalog as coordinator
import repair_catalog as repair

ROOT = build.ROOT
D = ROOT / "work/expansion40"
DEPLOYMENT = ("babeling-align-pilot-06-251-t4", "ap-hpqx7v2xugXBfhoqSRCxSq", "fu-MBJ7Lm2R8oiHfXhFE2W82r")


def check_alignment(req, alignment, context):
    require(alignment.reader_alignment_version == 5 and repair.structurally_valid(alignment, req),
            f"{context}: invalid links or stale version")
    wire = alignment.model_dump(mode="json", by_alias=True)
    require(any(True for _ in pilot.sentences(wire)), f"{context}: no sentence slots")
    pilot.validate(wire)
    return alignment


def verify_artifacts(out, manifest):
    source = manifest["source"]
    for i in range(manifest["pages"]):
        def data(key):
            return build.read(build.edition_path(out, i, key))
        editions = {lang: repair.TranslationResponsePayload.model_validate(data(lang))
                    for lang in manifest["languages"]}
        request = repair.source_request(editions[source])
        panes = {}
        for lang, edition in editions.items():
            if lang != source:
                require(not build.alignment_issue(request, edition), f"{out} {i+1}: invalid {lang} slots")
        for pair in manifest["pairs"]:
            name = "-".join(pair)
            alignment = repair.AlignResponse.model_validate(data(name))
            req = repair.pair_request(editions, pair)
            check_alignment(req, alignment, f"{out} {i+1}: {name}")
            for lang, pane in zip(pair, (alignment.src, alignment.tgt)):
                require(panes.setdefault(lang, pane) == pane, f"{out} {i+1}: inconsistent {lang} pane in {name}")


def metered():
    raw = subprocess.check_output([str(Path(sys.executable).with_name("modal")),
                                   "billing", "summary", "--json"], timeout=45)
    return float(json.loads(raw)["metered_cost"])


class Budget:
    """Account-wide reported usage can lag. Preserve the starting meter across resumes."""
    def __init__(self, path):
        self.path = path
        self.lock = Lock()
        self.last = None
        self.stopped = False

    def check(self):
        with self.lock:
            if self.stopped:
                raise RuntimeError("Modal spend guard stopped")
            if self.last is not None and time.monotonic() - self.last < 60:
                return
            self.stopped = True
            now = metered()
            start = build.read(self.path)["start"] if self.path.exists() else now
            build.save(self.path, dict(start=start, latest=now, checked=time.time()))
            if not 0 <= now - start < 19 or now >= 27:
                raise RuntimeError("Modal meter reset or spend threshold reached. Check account before resuming.")
            self.last = time.monotonic()
            self.stopped = False


def audit(book):
    out, m = book.out, book.manifest
    langs = [m["source"], *book.prompts]
    require(m["languages"] == langs and set(langs) == set(LANGUAGES) and
            m["pairs"] == [list(p) for p in combinations(langs, 2)], f"{out}: incomplete pair plan")
    layout = build.read(out / "layout.json")
    require(layout["language"] == m["source"] and layout["sha256"] == m["source_file_sha256"]
            and layout["sections"], f"{out}: layout mismatch")
    from catalog_pagination import link_references
    require(m.get("pagination_version") == 1 and layout.get("pagination", {}).get("version") == 1,
            f"{out}: rebuild with hybrid pagination")
    pagination = json.dumps(layout["pagination"], sort_keys=True)
    link_references(layout, book.requests)
    require(json.dumps(layout["pagination"], sort_keys=True) == pagination, f"{out}: stale print references")
    numbers = []
    for page in layout["pages"]:
        numbers.extend(page["catalog_pages"])
        text = "".join(b["text"] or "" for b in page["blocks"])
        actual = "".join(s.source for n in page["catalog_pages"] for p in book.requests[n-1].paragraphs
                         for s in p.sentences)
        require(repair.compact(text) == repair.compact(actual), f"{out}: text mismatch {page['source_page']}")
        for b in page["blocks"]:
            if b["image_key"]:
                require(layout["images"].get(b["image_key"]), f"{out}: missing image")
    for asset in layout["images"].values():
        require(asset and sha((out / asset).read_bytes()) == Path(asset).stem, f"{out}: broken image")
    require(numbers == list(range(1, m["pages"]+1)), f"{out}: discontinuous pages")
    for req in book.requests:
        for pid, par in enumerate(req.paragraphs):
            require(par.par_id == pid and par.sentences and all(
                s.sent_id == j and s.source.strip() for j, s in enumerate(par.sentences)),
                f"{out}: empty or disordered source slots")
    keys = [(i, lang) for lang in book.prompts for i in range(m["pages"])]
    units = 0
    for subset, data in coordinator.batches(book, keys, 0):
        units += coordinator.estimated_tokens(len(data))
        for (i, lang), line in zip(subset, data.splitlines(), strict=True):
            row = json.loads(line)
            require(row["custom_id"] == f"{i}:{lang}" and row["body"]["model"] == runtime.MODEL,
                    f"{out}: invalid request")
    return dict(id=out.name, source=m["source"], pages=m["pages"], translations=len(keys),
                alignments=m["pages"]*10, queue_estimate=units, signature=m["signature"],
                layout=sha((out/"layout.json").read_bytes()))


def reserved_tokens(index):
    """Count each pending batch in full, even while its pages are being saved."""
    total = 0
    for out, costs in index.items():
        pending = build.read(out/"pending.json")
        covered = set()
        for batch in pending:
            keys = {tuple(k) for k in batch["keys"]}
            require(keys <= costs.keys(), "Unrecognized first-run request")
            total += max(coordinator.estimated_tokens(batch["queue_units"]),
                         sum(costs[k] for k in keys))
            covered.update(keys)
        # Includes any unsubmitted, interrupted or retryable requests.
        total += sum(cost for (i, lang), cost in costs.items()
                     if (i, lang) not in covered and not build.edition_path(out, i, lang).exists())
    return total


def first_run_index(first):
    plan = build.read(first/"preflight.json")
    require(plan["selection"] == sha((first/"selection.json").read_bytes()), "First selection changed")
    signatures = {r["id"]: r["signature"] for r in plan["books"]}
    index = {}
    for r in build.read(first/"selection.json"):
        out = first/"bundles"/r["id"]
        # Read immutable prepared inputs only. Never run recovery in the live folder.
        requests, prompts, manifest = coordinator.resume_epub(
            D/"bundles"/r["id"], first/"editions"/r["file"], r["source"], r["targets"])
        require(manifest["signature"] == signatures[r["id"]] == build.read(out/"manifest.json")["signature"],
                "First run request signature mismatch")
        keys = [(i, lang) for lang in prompts for i in range(len(requests))]
        costs = {}
        for start in range(0, len(keys), 100):
            group = keys[start:start+100]
            lines = build.translation_batch(requests, prompts, group, 1).splitlines(keepends=True)
            costs.update((k, coordinator.estimated_tokens(len(line))) for k, line in zip(group, lines, strict=True))
        index[out] = costs
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "preflight", "run"])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--first20", action="store_true")
    group.add_argument("--second20", action="store_true")
    args = parser.parse_args()
    action = args.action
    first, second = ROOT/"work/expansion20", ROOT/"work/expansion20b"
    directory = first if args.first20 else second if args.second20 else D
    profile = "s7maestrobroccoli" if args.first20 else "babelingtestuser"
    deployment = (DEPLOYMENT[0], "ap-ZfMNQQxKT9p3HjsSs0EPZl", "fu-M447zUnXOoxAValpw1z8dK") if args.first20 else DEPLOYMENT
    per_language = 4 if args.first20 or args.second20 else 8
    selection = directory / "selection.json"
    rows = build.read(selection)
    require(Counter(r["source"] for r in rows) == Counter({l:per_language for l in LANGUAGES})
            and len({r["id"] for r in rows}) == len(rows) == per_language * len(LANGUAGES) and all(
                r["file"] == r["id"]+".epub" and len(r["targets"]) == 4 and
                set(r["targets"]) == set(LANGUAGES)-{r["source"]} for r in rows), "Unexpected title matrix")
    if args.second20:
        initial = build.read(first/"selection.json")
        require(rows == [r for r in build.read(D/"selection.json") if r not in initial]
                and {r["id"] for r in rows}.isdisjoint(r["id"] for r in initial),
                "Expected the remaining 20 titles only")
    with ExitStack() as locks:
        lock = locks.enter_context((directory / "run.lock").open("a"))
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "run":
            # Independent half locks allow the two halves but exclude the original full run.
            for half in ([directory] if directory != D else [first, second]):
                shared = locks.enter_context((ROOT/"work"/(half.name+".selection.lock")).open("a"))
                fcntl.flock(shared, fcntl.LOCK_EX | fcntl.LOCK_NB)
            for other in ([D] if directory != D else [first, second]):
                require(not (other/"meter.json").exists(), "Overlapping expansion already started.")
        if action == "prepare":
            for r in rows:
                out = directory/"bundles"/r["id"]
                out.mkdir(exist_ok=True, parents=True)
                fcntl.flock(locks.enter_context((out/".lock").open("a")), fcntl.LOCK_EX | fcntl.LOCK_NB)
                build.prepare_book(out, directory/"editions"/r["file"], r["source"], r["targets"], all_pairs=True)
            return
        require(all((directory/"bundles"/r["id"]/"manifest.json").exists() for r in rows), "Run prepare first")
        started = time.monotonic()
        books = coordinator.prepare(selection, directory/"editions", directory/"bundles", locks, started, resume_prepared=True)
        reports = [audit(b) for b in books]
        require(os.getenv("MODAL_PROFILE") == profile and not any(os.getenv(k) for k in ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET")),
                "Expected the catalog Modal profile with no token override")
        api, worker, evidence = runtime.providers(RELEASE, deployment_ids=deployment)
        identity = evidence["worker"]
        require(pilot.MODEL == "pilot-06-251-v1", "Review the new catalog model before expansion")
        identity.update(reader=pilot.MODEL, reader_version=5)
        require(build.read(directory/"local-student.json")["packaged_sha256"] == identity["sha256"],
                "Local student differs from release")
        code = [Path(__file__), Path(coordinator.__file__), Path(build.__file__), Path(repair.__file__),
                ROOT/"services/api/src/api/modal_worker.py", ROOT/"services/api/src/api/services/catalog_bucket.py", Path(runtime.__file__), Path(build.luna_translation.__file__),
                *sorted((ROOT/"scripts").glob("catalog_*.py")),
                *sorted((ROOT/"services/api/src/api/services").glob("*align*.py")),
                ROOT/"services/api/src/api/services/translation_pipeline.py",
                ROOT/"services/api/src/api/services/segmenter.py",
                ROOT/"packages/babeling-nlp/src/babeling_nlp/word_links.py",
                ROOT/"packages/babeling-nlp/src/babeling_nlp/phrase_alignment.py",
                ROOT/"packages/binaryalign/src/binaryalign/tokenization/segmenter.py",
                *sorted((ROOT/"services/api/src/api/parsing/epub").glob("*.py"))]
        sidecars = {f.name: sha(f.read_bytes()) for f in (directory / "editions").glob("*.pagination.json")}
        plan = dict(sidecars=sidecars, books=reports, selection=sha(selection.read_bytes()), providers=evidence,
                    expected=runtime.worker_files(identity), code={str(p.resolve().relative_to(ROOT)):sha(p.read_bytes()) for p in code})
        print({k:sum(r[k] for r in reports) for k in ("pages","translations","alignments","queue_estimate")})
        reserve = None
        if args.second20:
            index = first_run_index(first)
            def reserve():
                return reserved_tokens(index)
            print("First-run reservation", reserve(), flush=True)
        path = directory / "preflight.json"
        if action == "preflight":
            require(not (directory/"meter.json").exists(), "Cannot replace a started plan")
            print("Modal meter", metered())
            build.save(path, plan)
            print("Preflight passed. No submissions.")
            return
        require(build.read(path) == plan, "Source, profile, code or model drift since preflight")
        budget = Budget(directory/"meter.json")
        budget.check()
        canary = runtime.paid_canary(worker, identity)
        require(canary["reader_version"] == 5, "Pilot 06 required before translation")
        build.save(directory/"worker-canary.json", canary)

        def score(req):
            budget.check()
            return check_alignment(req, runtime.score_with(worker, req, reader=pilot.MODEL), "Pilot worker")

        coordinator.run(books, api, score, 8, QUEUE_TOKENS, started=started, keep_holds=True,
                        verify_artifacts=verify_artifacts, before_submit=budget.check, reserve_tokens=reserve)


if __name__ == "__main__":
    main()
