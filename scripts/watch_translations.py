#!/usr/bin/env python3
"""Watch the local catalog translation worker without contacting Luna."""

import argparse
import fcntl
import json
import time
from collections import Counter
from pathlib import Path

from watch_ui import View, elapsed, tone, watch

ROOT = Path(__file__).resolve().parents[1] / "work/catalog-eight"


def worker_state(complete, age, root=ROOT):
    if complete:
        return "COMPLETE"
    try:
        with (root / "finish.lock").open() as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return "RUNNING" if age < 600 else "STALE UPDATE"
    except FileNotFoundError:
        pass
    return "STOPPED"


def group(root):
    path = root / "progress.json"
    if not path.exists():
        manifest = json.loads((root / "full/manifest.json").read_text())
        state = worker_state(False, 0, root)
        if state == "RUNNING":
            state = "STARTING"
        elif any((root / "jobs").glob("*/job.json")):
            state = "STOPPED"
        else:
            state = "STAGED"
        return state, {"planned": manifest["requests"]}, ""
    with path.open() as stream:
        data = json.load(stream)
        age = max(0, int(time.time() - path.stat().st_mtime))
    return worker_state(data["complete"], age, root), data, elapsed(age) + " ago"


def combined():
    groups = [
        ("Arabic · Japanese · Korean", ROOT),
        ("Brazilian Portuguese", ROOT.with_name("catalog-portuguese")),
    ]
    sections = []
    for label, root in groups:
        try:
            sections.append((label, root, *group(root)))
        except (OSError, KeyError, json.JSONDecodeError) as exc:
            sections.append((label, root, "READ ERROR", {}, str(exc)))
    states = {entry[2] for entry in sections}
    state = next(
        s
        for s in (
            "READ ERROR",
            "STALE UPDATE",
            "STOPPED",
            "RUNNING",
            "STARTING",
            "STAGED",
            "COMPLETE",
        )
        if s in states
    )
    view = View(
        "Luna  /  Catalog translations",
        "CHECK WORKERS" if state == "STOPPED" else state,
    )
    for label, root, status, data, age in sections:
        view.line("")
        view.metrics((label.upper(), "heading"), (status, tone(status)), (age, "dim"))
        if not data:
            continue
        total = data["planned"]
        if "jobs" not in data:
            view.line(f"{total:,} planned · Waiting for the first worker report", "dim")
            continue
        for name, key in (
            ("Reserved", "reserved"),
            ("Luna finished", "batch_completed"),
            ("Reviewed", "reviewed"),
            ("Approved", "accepted"),
        ):
            view.progress(
                name, data[key], total, "good" if key == "accepted" else "live"
            )
        jobs = Counter(data["jobs"].values())
        view.metrics(
            (f"Batches {sum(jobs.values())}", "bold"),
            *((f"{n} {s.replace('_', ' ')}", tone(s)) for s, n in sorted(jobs.items())),
        )
        view.metrics(
            f"{total - data['reserved']:,} unreserved",
            f"{data['repaired']:,} repaired or recovered",
            (f"{data['held']:,} holds", "warn" if data["held"] else ""),
        )
        batch, standard = data["estimated_batch_usd"], data["estimated_standard_usd"]
        view.metrics(
            (f"${batch + standard:.3f} est.", "bold"),
            f"${batch:.3f} batch",
            f"${standard:.3f} standard",
            f"{data.get('standard_calls', 0):,} calls",
        )
        if data["held"]:
            view.line(f"Review → work/{root.name}/holds.json", "warn")
        if status in {"STOPPED", "STALE UPDATE"} or jobs["cancelled"] or jobs["failed"]:
            view.line(f"Inspect → work/{root.name}/finish.log", "warn")
    view.line("")
    view.line(
        "Costs include collected usage only. Reservations include retries.", "dim"
    )
    return view


def snapshot(args):
    if args.both:
        return combined()
    root = ROOT.with_name("catalog-portuguese") if args.portuguese else ROOT
    path = root / "progress.json"
    if not path.exists():
        raise SystemExit(f"No progress recorded yet in {root}")
    with path.open() as stream:
        age = max(0, int(time.time() - path.stat().st_mtime))
        data = json.load(stream)
    state = worker_state(data["complete"], age, root)
    total = data["planned"]
    jobs = Counter(data["jobs"].values())
    view = View("Luna  /  Catalog translations", state)
    view.metrics(
        "Brazilian Portuguese"
        if root.name == "catalog-portuguese"
        else "Arabic · Japanese · Korean",
        f"{data['updated']}  ({elapsed(age)} ago)",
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
        view.line(f"Review → work/{root.name}/holds.json", "warn")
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
        view.line(f"Inspect → work/{root.name}/finish.log", "warn")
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
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--both", action="store_true", help="Watch both translation groups"
    )
    mode.add_argument(
        "--portuguese", action="store_true", help="Watch Brazilian Portuguese"
    )
    watch(
        parser,
        snapshot,
        15,
        {"COMPLETE", "STOPPED"},
    )
