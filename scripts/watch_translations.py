#!/usr/bin/env python3
"""Watch the local catalog translation worker without contacting Luna."""

import argparse
import fcntl
import json
import time
from collections import Counter
from pathlib import Path

from watch_ui import View, elapsed, watch

ROOT = Path(__file__).resolve().parents[1] / "work/catalog-eight"


def worker_state(complete, age):
    if complete:
        return "COMPLETE"
    try:
        with (ROOT / "finish.lock").open() as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return "RUNNING" if age < 600 else "STALE UPDATE"
    except FileNotFoundError:
        pass
    return "STOPPED"


def snapshot(args):
    path = ROOT / "progress.json"
    with path.open() as stream:
        age = max(0, int(time.time() - path.stat().st_mtime))
        data = json.load(stream)
    state = worker_state(data["complete"], age)
    total = data["planned"]
    jobs = Counter(data["jobs"].values())
    view = View("Luna  /  Catalog translations", state)
    view.metrics(
        "Arabic · Japanese · Korean", f"{data['updated']}  ({elapsed(age)} ago)"
    )
    view.section("Translation progress")
    for label, key in [
        ("Reserved", "reserved"),
        ("Luna finished", "batch_completed"),
        ("Reviewed", "reviewed"),
        ("Approved", "accepted"),
    ]:
        view.progress(label, data[key], total, "good" if key == "accepted" else "live")
    view.metrics(
        f"{total - data['reserved']:,} unreserved",
        f"{data['repaired']:,} repaired or recovered",
        (f"{data['held']:,} manual holds", "warn" if data["held"] else ""),
    )
    if data["held"]:
        view.line("Review → work/catalog-eight/holds.json", "warn")
    view.section(f"Batches  /  {sum(jobs.values()):,}")
    view.counts(jobs)
    view.line(
        "Reservations include retries. Review starts when batch files arrive.", "dim"
    )
    if jobs["failed"]:
        view.line(
            "Empty capacity rejections retry automatically. Check other failures.",
            "warn",
        )
    if state in {"STOPPED", "STALE UPDATE"} or jobs["cancelled"] or jobs["failed"]:
        view.line("Inspect → work/catalog-eight/finish.log", "warn")
    batch, standard = data["estimated_batch_usd"], data["estimated_standard_usd"]
    view.section("Recorded fees  /  estimate")
    view.metrics(
        (f"${batch + standard:.3f} total", "bold"),
        f"${batch:.3f} batch",
        f"${standard:.3f} standard",
        f"{data.get('standard_calls', 0):,} standard calls",
    )
    view.line("Excludes usage awaiting collection or review.", "dim")
    return view


if __name__ == "__main__":
    watch(
        argparse.ArgumentParser(description=__doc__),
        snapshot,
        15,
        {"COMPLETE", "STOPPED"},
    )
