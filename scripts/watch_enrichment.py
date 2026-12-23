#!/usr/bin/env python3
"""Read-only dashboard for the 75% run. No API calls, submissions or secrets."""

import argparse
import fcntl
import json
import os
import shutil
import sqlite3
import sys
import time
from collections import Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "work/enrichment/level75"
REFRESH = 15
PASSES = (("draft", "Drafting"), ("strict", "Strict review"), ("contrast", "Back-translation"))
ESTIMATE = dict(draft=3.67, strict=7.75, contrast=9.26)
GOOD, WARN, BAD, LIVE, DIM, BOLD = "32", "33", "31", "36", "2", "1"


@lru_cache(maxsize=1)
def draft_keys():
    return {json.loads(line)[0]
            for path in (ROOT / "draft").glob("*/map.jsonl")
            for line in path.read_text().splitlines()}


def worker_running():
    with (ROOT / "worker.lock").open() as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def batches(stage):
    """Totals for one pass, including any retry folders."""
    out = Counter()
    for folder in ROOT.glob(stage + "*"):
        if folder.suffix == ".building":
            out["building"] += 1
            continue
        if not (folder / "manifest.json").exists():
            continue
        for name, requests, slots, _ in json.loads((folder / "manifest.json").read_text())["shards"]:
            shard = folder / name
            out["shards"] += 1
            out["requests"] += requests
            out["slots"] += slots
            status = {}
            if (shard / "status.json").exists():
                status = json.loads((shard / "status.json").read_text())
            out["completed"] += status.get("completed", 0)
            out["failed"] += status.get("failed", 0)
            if (shard / "imported").exists():
                out["imported"] += 1
            elif (shard / "batch.id").exists():
                out["active"] += 1
            else:
                out["waiting"] += 1
    return out


def read():
    heartbeat = json.loads((ROOT / "heartbeat.json").read_text())
    age = max(0, int(time.time() - heartbeat["time"]))
    with closing(sqlite3.connect((ROOT / "run.sqlite").as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        db.execute("BEGIN")
        planned = db.execute("SELECT expected FROM run_config").fetchone()[0]
        codes = {(stage, code): n for stage, code, n in
                 db.execute("SELECT stage,code,count(*) FROM audit GROUP BY 1,2")}
        spend = Counter()
        keys = draft_keys()
        for key, cost in db.execute("SELECT request,(input_tokens*.05+output_tokens*.25)/1e6 FROM receipt"):
            spend["draft" if key in keys else "review"] += cost
    running, hold = worker_running(), (ROOT / "HOLD_AFTER_STRICT").exists()
    if (ROOT / "finished").exists():
        state = "COMPLETE"
    elif (ROOT / "PAUSE").exists():
        state = "PAUSED"
    elif running:
        state = "STALE" if age > 600 else "RUNNING"
    elif hold and heartbeat["wave"].startswith("strict"):
        state = "AWAITING REVIEW"
    else:
        state = "STOPPED"
    stats = {stage: batches(stage) for stage, _ in PASSES}
    log = (ROOT / "worker.log").read_text().strip().splitlines()
    return dict(state=state, age=age, wave=heartbeat["wave"], hold=hold, planned=planned,
                codes=codes, spend=spend, stats=stats, log=log[-1] if log else "")


def reviewed(data, stage):
    total = ok = 0
    for (name, code), n in data["codes"].items():
        if name == stage:
            total += n
            ok += n if code == "OK" or stage == "draft" and not code.startswith("held") else 0
    return total, ok


def render(data, columns, color, live):
    width = max(36, min(96, columns - 1)) - 4
    lines = []

    def style(text, code):
        return f"\033[{code}m{text}\033[0m" if color and code else text

    def rule(left, right):
        lines.append(style(left + "─" * (width + 2) + right, DIM))

    def row(text="", code="", length=None):
        if length is None:
            text = text[:width]
            length, text = len(text), style(text, code)
        edge = style("│", DIM)
        lines.append(f"{edge} {text}{' ' * (width - length)} {edge}")

    def pair(label, value, code=""):
        if len(label) + len(value) < width:
            row(label + value.rjust(width - len(label)), code)
        else:
            row(label, code)
            row(value.rjust(width), code)

    def bar(count, total, code):
        filled = min(width, width * count // total) if total else 0
        row(style("█" * filled, code) + style("░" * (width - filled), DIM), length=width)

    state = data["state"]
    tone = {"RUNNING": "1;36", "COMPLETE": "1;32", "STOPPED": "1;31"}.get(state, "1;33")
    rule("╭", "╮")
    pair("DICTIONARY ENRICHMENT", state, tone)
    pair(f"Current pass: {data['wave']}", f"worker checked {data['age'] // 60}m {data['age'] % 60:02}s ago", DIM)
    if state in ("STOPPED", "STALE"):
        row("Check work/enrichment/level75/worker.log", BAD)
        row(data["log"], DIM)
    if state == "AWAITING REVIEW":
        row("Strict review finished. Next, sample it:", WARN)
        row("python -m scripts.lexicon.strict_sample", BOLD)

    for stage, title in PASSES:
        rule("├", "┤")
        s = data["stats"][stage]
        done, ok = reviewed(data, stage)
        total = data["planned"] if stage == "draft" else s["slots"]
        if not s["shards"]:
            note = "preparing files" if s["building"] else (
                "held until you approve" if stage == "contrast" and data["hold"] else "not started")
            pair(title, note, WARN if data["hold"] and stage == "contrast" else DIM)
            continue
        finished = s["imported"] == s["shards"]
        code = GOOD if finished else LIVE
        pair(title, "DONE" if finished else "IN PROGRESS", "1;" + code)
        # Provider progress moves first; results are imported one whole batch at a time.
        pair("Requests answered", f"{s['completed']:,} / {s['requests']:,}  {s['completed'] / s['requests']:7.2%}")
        bar(s["completed"], s["requests"], code)
        pair("Translations imported", f"{done:,} / {total:,}  {done / total:7.2%}" if total else f"{done:,}")
        pair("Batches", f"{s['imported']} imported · {s['active']} active · {s['waiting']} waiting")
        if done:
            label = "kept" if stage == "draft" else "approved"
            pair(f"  {label.title()}", f"{ok:,}  ({ok / done:.1%})", GOOD)
            pair("  Held" if stage == "draft" else "  Rejected", f"{done - ok:,}  ({(done - ok) / done:.1%})", WARN)
        if s["failed"]:
            pair("Failed requests", f"{s['failed']:,}", BAD)

    rule("├", "┤")
    pair("Drafting spend", f"${data['spend']['draft']:.2f}  (est. ${ESTIMATE['draft']:.2f})")
    estimate = ESTIMATE["strict"] + (0 if data["hold"] else ESTIMATE["contrast"])
    pair("Review spend, imported", f"${data['spend']['review']:.2f}  (est. ${estimate:.2f})", BOLD)
    rule("├", "┤")
    pair(time.strftime("%Y-%m-%d %H:%M:%S"), f"{REFRESH}s refresh · Ctrl+C quit" if live else "snapshot", DIM)
    rule("╰", "╯")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Print one snapshot and exit")
    args = parser.parse_args()
    tty = sys.stdout.isatty() and os.environ.get("TERM") not in (None, "dumb")
    live = tty and not args.once
    color = tty and "NO_COLOR" not in os.environ
    previous = []
    try:
        if live:
            print("\033[?1049h\033[?25l", end="")
        while True:
            columns, height = shutil.get_terminal_size((100, 50))
            try:
                data = read()
                previous = render(data, columns, color, live)
                error = ""
            except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
                if not live:
                    sys.exit(f"Cannot read progress: {exc}")
                data, error = None, f"Read error, retrying: {exc}"[:columns - 1]
            frame = previous + ([error] if error else [])
            if not live:
                print("\n".join(frame))
                return
            if len(frame) > height:
                frame = frame[:height - 1] + ["Enlarge the terminal to see the rest"[:columns - 1]]
            print("\033[H\033[2J" + "\n".join(frame), end="", flush=True)
            if data and data["state"] in ("COMPLETE", "AWAITING REVIEW", "STOPPED"):
                break
            time.sleep(REFRESH)
        final = previous
    except KeyboardInterrupt:
        final = previous
    finally:
        if live:
            print("\033[?25h\033[?1049l", end="", flush=True)
    if live:
        print("\n".join(final))


if __name__ == "__main__":
    main()
