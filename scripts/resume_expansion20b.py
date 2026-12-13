"""Resume the second half with its frozen sources and a separate workspace meter."""

import argparse
import fcntl
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

import expand_catalog as e
from expand_catalog import build, require, sha
from expansion_gpu import GroupedScorer

D = e.ROOT / "work/expansion20b"
PROFILE = os.getenv("BABELING_EXPANSION_PROFILE", "")
METER = D / f"meter-{PROFILE}.json"


class Budget(e.Budget):
    def check(self):
        with self.lock:
            require(not self.stopped, "Run 2 spend guard stopped")
            if self.last is not None and time.monotonic() - self.last < 60:
                return
            self.stopped = True
            now = e.metered()
            state = (
                build.read(self.path)
                if self.path.exists()
                else {"start": now, "profile": PROFILE}
            )
            require(state["profile"] == PROFILE, "Wrong workspace meter")
            build.save(self.path, dict(state, latest=now, checked=time.time()))
            require(
                0 <= now - state["start"] < 10 and now < 27.5,
                "Check Modal credits before resuming",
            )
            self.last = time.monotonic()
            self.stopped = False


def sample(scorer):
    cases = [
        ("edad-de-oro", 25),
        ("contes-jour-nuit", 46),
        ("novelle-per-un-anno", 7),
        ("max-und-moritz", 9),
        ("edad-de-oro", 132),
        ("contes-jour-nuit", 92),
    ]
    start = time.monotonic()
    for book, page in cases:
        b = D / "bundles" / book
        m = build.read(b / "manifest.json")
        folder = b / "pages" / f"{page:05}"
        editions = {
            l: e.repair.TranslationResponsePayload.model_validate(
                build.read(folder / (l + ".json"))
            )
            for l in m["languages"]
        }
        requests = [e.repair.pair_request(editions, p) for p in m["pairs"]]
        with ThreadPoolExecutor(10) as pool:
            results = list(pool.map(scorer, requests))
        for p, result in zip(m["pairs"], results, strict=True):
            saved = build.read(folder / ("-".join(p) + ".json"))
            actual = result.model_dump(mode="json", by_alias=True)
            require(
                actual == saved,
                f"Reader mismatch {book} {page} {p}: {[k for k in actual if saved.get(k) != actual[k]]}",
            )
        print("Matched", book, page, flush=True)
    return {
        "verified": len(cases) * 10,
        "calls": scorer.calls,
        "seconds": time.monotonic() - start,
    }


def worker_check(plan):
    from catalog_pairs import model_check

    require(
        PROFILE and Path(PROFILE).name == PROFILE
        and os.getenv("MODAL_PROFILE") == PROFILE
        and all(path == METER for path in D.glob("meter-*.json"))
        and not any(os.getenv(k) for k in ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET")),
        "Wrong Modal profile or explicit token",
    )
    model_check()
    identity = plan["providers"]["worker"]
    require(
        e.runtime.worker_files(identity) == plan["expected"]
        and sha(Path(os.environ["BINARYALIGN_CKPT_PATH"]).read_bytes())
        == identity["sha256"],
        "Pilot weights or loader changed",
    )
    require(
        Path(os.environ["BINARYALIGN_READER_DIR"]).resolve()
        == e.ROOT / "artifacts/binaryalign/pilot-06",
        "Unexpected Pilot directory",
    )


def inventory(books):
    counts = {
        "saved": 0,
        "pending": 0,
        "held": 0,
        "unqueued": 0,
        "aligned": 0,
        "missing_pairs": 0,
    }
    jobs = {}
    for b in books:
        require(
            not (b.out / "submitting.json").exists(),
            "Reconcile interrupted submission first",
        )
        queued = set()
        for record in b.pending:
            require(record["name"] not in jobs, "Duplicate batch ID")
            jobs[record["name"]] = record
            for i, lang in record["keys"]:
                require(
                    0 <= i < len(b.requests)
                    and lang in b.prompts
                    and (i, lang) not in queued,
                    f"Invalid or duplicate pending key in {b.out}",
                )
                queued.add((i, lang))
        for i in range(len(b.requests)):
            existing = {
                p.stem for p in (b.out / "pages" / f"{i + 1:05}").glob("*.json")
            }
            for lang in b.prompts:
                if (b.out / ".translation-review" / f"{i + 1:05}-{lang}.json").exists():
                    counts["held"] += 1
                elif lang in existing:
                    counts["saved"] += 1
                elif (i, lang) in queued:
                    counts["pending"] += 1
                else:
                    counts["unqueued"] += 1
            for x, y in b.manifest["pairs"]:
                if f"{x}-{y}" in existing:
                    require(
                        x in existing and y in existing,
                        f"Orphan pair {b.out} {i + 1} {x}-{y}",
                    )
                    counts["aligned"] += 1
                else:
                    counts["missing_pairs"] += 1
    print("Run 2 inventory", counts, "batches", len(jobs), flush=True)
    return jobs


def check_batches(api, jobs):
    # A partially collected batch can contain already accepted pages.
    # Never clear its ledger or resubmit those keys.
    remaining = jobs.copy()

    def check(job):
        record = remaining.pop(job.id)
        require(
            job.input_file_id == record["file_id"] and job.endpoint == "/v1/responses",
            f"Unexpected input for {job.id}",
        )
        if job.status == "completed":
            require(
                job.output_file_id and job.request_counts.total == len(record["keys"]),
                f"Incomplete batch output {job.id}",
            )
        else:
            require(
                job.status in ("validating", "in_progress", "finalizing"),
                f"{job.id} {job.status}",
            )

    if remaining:
        for i, job in enumerate(api.batches.list(limit=100)):
            if job.id in remaining:
                check(job)
            if not remaining or i >= 299:
                break
        for key in list(remaining):
            check(api.batches.retrieve(key))


def main(action):
    with ExitStack() as locks:
        for path in (D / "run.lock", D.parent / "expansion20b.selection.lock"):
            fcntl.flock(
                locks.enter_context(path.open("a")), fcntl.LOCK_EX | fcntl.LOCK_NB
            )
        plan = build.read(D / "preflight.json")
        selection = D / "selection.json"
        first = D.parent / "expansion20"
        require(
            not (e.D / "meter.json").exists()
            and sha(selection.read_bytes()) == plan["selection"]
            and build.read(selection)
            == [
                r
                for r in build.read(e.D / "selection.json")
                if r not in build.read(first / "selection.json")
            ],
            "Selection changed or overlapping run started",
        )
        require(
            all(sha((e.ROOT / k).read_bytes()) == v for k, v in plan["code"].items()),
            "Prepared pipeline code changed",
        )
        require(
            {
                p.name: sha(p.read_bytes())
                for p in (D / "editions").glob("*.pagination.json")
            }
            == plan["sidecars"],
            "Pagination sidecars changed",
        )
        worker_check(plan)
        started = time.monotonic()
        books = e.coordinator.prepare(
            selection,
            D / "editions",
            D / "bundles",
            locks,
            started,
            resume_prepared=True,
        )
        require([e.audit(b) for b in books] == plan["books"], "Source or prompt drift")
        provider = plan["providers"]
        api = build.luna_translation.client()
        require(
            str(api.base_url) == provider["provider"] == "https://api.openai.com/v1/"
            and build.luna_translation.MODEL
            == provider["model"]
            == api.models.retrieve(e.runtime.MODEL).id
            and sha(Path(provider["prompt"]).read_bytes()) == provider["prompt_sha256"],
            "Translation provider or prompt mismatch",
        )
        jobs = inventory(books)
        check_batches(api, jobs)
        index = e.first_run_index(first)
        print("Reserved for first run", e.reserved_tokens(index), flush=True)
        if action == "preflight":
            print(
                "Workspace", PROFILE, "metered USD", e.metered(), "No work submitted."
            )
            return
        require(action in ("canary", "run"), "Unexpected action")
        from api.modal_catalog_pilot import CatalogPilot, app

        budget = Budget(METER)
        budget.check()
        with app.run(environment_name="main"):
            scorer = GroupedScorer(CatalogPilot().score.remote, budget)
            report = sample(scorer)
            build.save(D / "grouped-canary.json", report)
            print("T4 parity test", report, flush=True)
            if action == "canary":
                return
            e.coordinator.run(
                books,
                api,
                scorer,
                e.pilot.PILOT_CATALOG_GPUS * scorer.size,
                e.QUEUE_TOKENS,
                started=started,
                keep_holds=True,
                verify_artifacts=e.verify_artifacts,
                before_submit=budget.check,
                reserve_tokens=lambda: e.reserved_tokens(index),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["preflight", "canary", "run"])
    main(parser.parse_args().action)
