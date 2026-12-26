"""Read-only monitor for Arabic Batch and the Japanese selective Luna worker."""

import argparse
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "outputs"
AR = ROOT / "audio-first-arabic"
JA = ROOT / "audio-first-ja"
PLAN = ROOT / "audio-first-expansion/ja/readings/luna-requests.json"


@dataclass
class Run:
    name: str
    state: str
    total: int
    done: int
    failed: int
    details: list
    severity: str = "36"


def arabic():
    active = AR / "active.json"
    path = (
        active
        if active.exists()
        else max(AR.glob("batch_*.json"), key=lambda p: p.stat().st_mtime)
    )
    receipt = json.loads(path.read_bytes())
    groups = receipt["groups"]
    total = len(groups)
    notes = [("Sentences submitted", f"{sum(map(len, groups.values())):,}", "2")]
    if path == active:
        from openai import OpenAI

        job = OpenAI(timeout=6, max_retries=0).batches.retrieve(receipt["id"])
        counts = job.request_counts
        done = counts.completed if counts else 0
        failed = counts.failed if counts else 0
        state = job.status.replace("_", " ").upper()
        color = "36"
        if job.status == "completed":
            state, color = "COLLECTING", "33"
        elif job.status in ("cancelled", "expired", "failed"):
            color = "31"
    else:
        output = AR / (receipt["id"] + "-output.jsonl")
        done = incomplete = 0
        if output.exists():
            with output.open() as stream:
                for line in stream:
                    response = json.loads(line).get("response") or {}
                    if response.get("status_code") == 200:
                        done += 1
                        incomplete += (response.get("body") or {}).get(
                            "status"
                        ) != "completed"
        if incomplete:
            notes.append(("Incomplete responses", f"{incomplete:,}", "33"))
        failed = total - done
        # Edits change reading keys. Keep the receipt for transport counts only.
        import arabic as ar

        cache = ar.read(AR / "readings.json")
        required = {ar.key(row): row["ar"] for row in ar.read(AR / "snapshot.json")}
        missing = sum(not ar.valid(text, cache.get(k)) for k, text in required.items())
        notes.append(("Missing readings", f"{missing:,}", "33" if missing else "32"))
        state, color = ("REVIEW", "33") if missing else ("COLLECTED", "32")
    return Run("Arabic", state, total, done, failed, notes, color)


def japanese():
    log = (JA / "selective.log").read_text().splitlines()
    total = int(log[0].split()[1])
    cache = JA / "luna"
    files = list(cache.glob("*.json"))
    answers = set()
    empty = 0
    for p in files:
        data = json.loads(p.read_bytes())
        for i, key in enumerate(data["keys"]):
            answers.add(key)
            empty += not data["answers"].get(str(i), "").strip()
    pending = list(cache.glob("*.pending"))
    planned = json.loads(PLAN.read_bytes())
    count = len(answers | planned.keys())
    age = int(
        time.time()
        - max(
            [p.stat().st_mtime for p in files]
            + [(JA / "selective.log").stat().st_mtime]
        )
    )
    notes = [
        ("Sentences returned", f"{len(answers):,} / {count:,}", "32"),
        ("Open requests", str(len(pending)), "36"),
        ("Missing answers", str(empty), "31" if empty else "2"),
    ]
    state, color = "RUNNING", "36"
    if any("Traceback (" in line for line in log):
        state, color = "WORKER ERROR", "31"
    elif (JA / "STOP-LUNA").exists():
        state, color = "STOP REQUESTED", "33"
    elif len(files) == total:
        state, color = ("REVIEW", "33") if empty else ("RETURNED", "32")
    elif age > 180:
        state, color = "NO RECENT RESULTS", "33"
    if len(files) < total:
        notes.append(("Last update", f"{age:,}s ago", "33" if age > 180 else "2"))
    return Run("Japanese", state, total, len(files), 0, notes, color)


def snapshot():
    runs = []
    for name, read in [("Arabic", arabic), ("Japanese", japanese)]:
        try:
            runs.append(read())
        except Exception as exc:  # noqa: BLE001 - isolate provider failures so the other run stays visible
            runs.append(
                Run(
                    name,
                    "UNAVAILABLE",
                    0,
                    0,
                    0,
                    [("Read error", type(exc).__name__, "31")],
                    "31",
                )
            )
    return runs


def dashboard(runs, columns, color, interval):
    width = max(18, min(96, columns - 1) - 4)
    lines = []

    def style(s, c):
        return f"\033[{c}m{s}\033[0m" if color else s

    def rule(a, b):
        lines.append(style(a + "─" * (width + 2) + b, "2"))

    def row(s, c="0"):
        lines.append(style("│ ", "2") + style(s.ljust(width), c) + style(" │", "2"))

    def pair(k, v, c="0"):
        if len(k) + len(v) >= width:
            row(k, c)
            row(v.rjust(width), c)
        else:
            row(k + v.rjust(width - len(k)), c)

    def bar(n, t):
        pair(f"{n:,} / {t:,} requests", f"{100 * n / t:.1f}%", "1")
        filled = width * n // t
        lines.append(
            style("│ ", "2")
            + style("█" * filled, "32" if n == t else "36")
            + style("░" * (width - filled) + " │", "2")
        )

    total = sum(r.total for r in runs)
    done = sum(r.done + r.failed for r in runs)
    error = any(r.failed or r.severity == "31" for r in runs)
    warning = any(r.severity == "33" for r in runs)
    state, c = (
        ("CHECK RUNS", "31")
        if error
        else ("ATTENTION", "33")
        if warning
        else ("COMPLETE", "32")
        if done == total
        else ("IN PROGRESS", "36")
    )
    rule("╭", "╮")
    pair("LUNA READINGS", state, "1;" + c)
    if all(r.total for r in runs):
        bar(done, total)
    for r in runs:
        rule("├", "┤")
        pair(r.name, r.state, "1;" + r.severity)
        if r.total:
            bar(r.done + r.failed, r.total)
            if r.name == "Arabic":
                pair("Failed requests", f"{r.failed:,}", "31" if r.failed else "2")
        for detail in r.details:
            pair(*detail)
    rule("├", "┤")
    pair(
        time.strftime("%H:%M:%S"),
        f"{interval}s refresh · Ctrl+C" if interval else "Snapshot",
        "2",
    )
    rule("╰", "╯")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=int, default=10, metavar="SECONDS")
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("interval must be positive")
    tty = sys.stdout.isatty()
    live = tty and not args.once
    try:
        while True:
            runs = snapshot()
            text = dashboard(
                runs,
                shutil.get_terminal_size().columns,
                tty and "NO_COLOR" not in os.environ,
                0 if args.once else args.interval,
            )
            if live:
                text = "\033[H" + text.replace("\n", "\033[K\n") + "\033[J"
            print(text, end="" if live else "\n", flush=True)
            if args.once or all(
                r.state in {"COLLECTED", "RETURNED", "REVIEW"} for r in runs
            ):
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass
    finally:
        if live:
            print()


if __name__ == "__main__":
    main()
