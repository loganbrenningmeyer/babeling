#!/usr/bin/env python3
"""Read-only dashboard for the 75% run. No API calls, submissions or secrets."""

import argparse
import fcntl
import json
import sqlite3
import time
from collections import Counter
from pathlib import Path

from watch_ui import View, elapsed, watch

ROOT = Path(__file__).resolve().parents[1] / "work/enrichment/level75"


def snapshot(args):
    hb = json.loads((ROOT / "heartbeat.json").read_text())
    age = int(time.time() - hb["time"])
    state = "STOPPED"
    with (ROOT / "worker.lock").open() as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            state = "RUNNING"
    if (ROOT / "finished").exists():
        state = "COMPLETE"
    elif (ROOT / "PAUSE").exists():
        state = "PAUSED"
    elif state == "RUNNING" and age > 600:
        state = "STALE UPDATE"
    view = View("Luna  /  Dictionary enrichment", state)
    view.metrics(
        f"Wave  {hb['wave']}",
        f"Last poll  {elapsed(age)} ago",
        "Coverage below 75% · 32 directions",
    )
    if state in {"STOPPED", "STALE UPDATE"}:
        view.line("Inspect → work/enrichment/level75/worker.log", "warn")
    view.section("Batch requests")
    for folder in sorted(ROOT.iterdir(), key=lambda p: p.stat().st_mtime):
        if not (folder / "manifest.json").exists() or folder.name.endswith(".building"):
            continue
        jobs = json.loads((folder / "manifest.json").read_text())["shards"]
        statuses = Counter()
        done = total = failed = 0
        for name, n, slots, digest in jobs:
            p = folder / name
            total += n
            if (p / "status.json").exists():
                b = json.loads((p / "status.json").read_text())
                done += b["completed"]
                failed += b["failed"]
                statuses["imported" if (p / "imported").exists() else b["status"]] += 1
            else:
                statuses[
                    "submitting/submitted" if (p / "batch.id").exists() else "waiting"
                ] += 1
        view.progress(folder.name, done, total)
        view.metrics(
            (f"{failed:,} failed requests", "bad" if failed else "dim"),
            f"{len(jobs):,} batches",
        )
        view.counts(statuses)
    db = sqlite3.connect(
        (ROOT / "run.sqlite").as_uri() + "?mode=ro", uri=True, timeout=10
    )
    try:
        db.execute("BEGIN")
        planned = db.execute("select expected from run_config").fetchone()[0]
        total, approved, held, empty, pending = db.execute(
            """select count(*),sum(verdict='accepted'),sum(verdict like 'held:%'),sum(gloss=''),sum(verdict is null) from draft"""
        ).fetchone()
        spend = db.execute(
            "select sum(input_tokens*.05+output_tokens*.25)/1000000 from receipt"
        ).fetchone()[0]
    finally:
        db.close()
    view.section("Drafts  /  imported after each batch finishes")
    view.progress("Imported", total, planned, "good")
    view.metrics(
        (f"{approved or 0:,} approved", "good"),
        f"{pending or 0:,} undecided",
        (f"{held or 0:,} held", "warn" if held else ""),
        f"{empty or 0:,} empty",
    )
    view.section("Estimated fees")
    view.metrics(
        (f"${spend or 0:.3f} imported receipts", "bold"), "$20.68 projected run"
    )
    view.line("This run excludes publication and recovery.", "dim")
    return view


if __name__ == "__main__":
    watch(
        argparse.ArgumentParser(description=__doc__),
        snapshot,
        30,
        {"COMPLETE", "STOPPED"},
    )
