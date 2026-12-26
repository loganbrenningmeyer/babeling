#!/usr/bin/env python3
"""Read-only terminal view of an offline catalog alignment run.

    watch_alignment.py [RUN_FOLDER] [--once] [--interval SECONDS]

RUN_FOLDER holds full/, results/ and align.log. It defaults to this file's folder.
"""

import argparse
import gzip
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

WINDOW = 600  # seconds of finished pages used for the speed estimate
TTY = sys.stdout.isatty()
COLOR = TTY and "NO_COLOR" not in os.environ
CODES = dict(green=32, yellow=33, red=31, cyan=36, dim=2, bold=1)


def paint(text, *names):
    if not COLOR or not names:
        return text
    return f"\x1b[{';'.join(str(CODES[n]) for n in names)}m{text}\x1b[0m"


def plain_length(text):
    return len(re.sub(r"\x1b\[[0-9;]*m", "", text))


def bar(done, total, width):
    filled = int(width * done / total) if total else 0
    return paint("█" * filled, "green" if done == total else "cyan") + paint(
        "░" * (width - filled), "dim"
    )


def inventory(root):
    """Pages per book, read once from the frozen dataset."""
    manifest = json.loads((root / "full/manifest.json").read_text())
    books = {}
    for shard in manifest["shards"]:
        for page in json.loads(gzip.decompress((root / "full" / shard["file"]).read_bytes())):
            books.setdefault(page["book"], set()).add(page["page"])
    return {b: len(p) for b, p in books.items()}, len(manifest["pairs"])


def finished(root):
    """Finished pages per book and the time each receipt was written."""
    done, times = {}, []
    results = root / "results"
    if results.is_dir():
        for folder in os.scandir(results):
            if folder.is_dir():
                stamps = [f.stat().st_mtime for f in os.scandir(folder) if f.name.endswith(".sha256")]
                done[folder.name] = len(stamps)
                times += stamps
    return done, times


def running():
    for entry in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            args = entry.read_bytes().split(b"\0")
        except OSError:
            continue
        if any(a.endswith(b"catalog_gpu.py") for a in args) and b"full" in args:
            if b"tmux" not in args[0]:
                return True
    return False


def last_error(root):
    log = root / "align.log"
    if not log.is_file():
        return ""
    for line in reversed(log.read_text(errors="replace").splitlines()[-40:]):
        if re.match(r"\w*(Error|Exception)\b|.*Error:", line):
            return line.strip()
    return ""


def clock(seconds):
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours}h {rest // 60:02d}m" if hours else f"{rest // 60}m"


def screen(root, books, pairs, interval, once):
    done, times = finished(root)
    total, count = sum(books.values()), sum(done.values())
    now = time.time()
    recent = sorted(t for t in times if t > now - WINDOW)
    rate = (len(recent) - 1) / (now - recent[0]) if len(recent) > 1 and now > recent[0] else 0
    alive = running()
    if count == total:
        status, color = "FINISHED", "green"
    elif alive:
        status, color = ("RUNNING", "cyan") if recent and now - recent[-1] < 180 else ("RUNNING · no new page for 3 min", "yellow")
    else:
        status, color = "STOPPED before finishing", "red"

    width = max(46, min(shutil.get_terminal_size((80, 40)).columns, 84))
    inner = width - 4
    lines = []

    def row(text=""):
        lines.append(paint("│ ", "dim") + text + " " * max(0, inner - plain_length(text)) + paint(" │", "dim"))

    def rule(left="├", right="┤"):
        lines.append(paint(left + "─" * (width - 2) + right, "dim"))

    def pair(label, value, *style):
        row(label + paint(value.rjust(inner - len(label)), *style))

    rule("╭", "╮")
    row(paint("WORD ALIGNMENT", "bold") + " " * max(1, inner - 14 - len(status)) + paint(status, color, "bold"))
    rule()
    share = f" {100 * count / total:5.1f}%"
    row(bar(count, total, inner - len(share)) + share)
    pair("Pages", f"{count:,} / {total:,}")
    pair("Language pairs aligned", f"{count * pairs:,} / {total * pairs:,}", "dim")
    rule()
    whole = sum(done.get(b, 0) == n for b, n in books.items())
    pair("Books finished", f"{whole} / {len(books)}", "green" if whole == len(books) else "cyan")
    active = [b for b, n in books.items() if 0 < done.get(b, 0) < n]
    name = max(12, min(30, inner // 2 - 4))
    for book in active[:4]:
        label = book if len(book) <= name else book[: name - 1] + "…"
        numbers = f" {done[book]:>4} / {books[book]:<4}"
        row(label.ljust(name) + " " + bar(done[book], books[book], max(6, inner - name - 1 - len(numbers))) + numbers)
    rule()
    pair("Speed, last 10 min", f"{rate:.1f} pages/s" if rate and alive else "—")
    if alive and rate and count < total:
        left = (total - count) / rate
        finish = datetime.now() + timedelta(seconds=left)
        pair("Time left", clock(left))
        pair("Expected finish", finish.strftime("%a %-I:%M %p"), "cyan")
    if times:
        pair("Last page saved", clock(now - max(times)) + " ago", "dim")
    error = "" if alive or count == total else last_error(root)
    if error:
        rule()
        row(paint(error[:inner], "red"))
        row(paint("Finished pages are saved. Restarting resumes."[:inner], "dim"))
    rule("╰", "╯")
    if not once:
        lines.append(paint(f"  Refreshes every {interval}s · Ctrl+C closes only this view", "dim"))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=int, default=5)
    args = parser.parse_args()
    if not (args.root / "full/manifest.json").is_file():
        parser.error(f"No alignment dataset in {args.root}")
    once = args.once or not TTY
    print("Reading the page list…", end="\r" if TTY else "\n", flush=True)
    books, pairs = inventory(args.root)
    if once:
        print(screen(args.root, books, pairs, args.interval, True))
        return
    # The alternate screen keeps the shell's history intact.
    print("\x1b[?1049h\x1b[?25l", end="")
    try:
        while True:
            text = screen(args.root, books, pairs, args.interval, False)
            print("\x1b[H\x1b[2J" + text, flush=True)
            time.sleep(max(1, args.interval))
    except KeyboardInterrupt:
        pass
    finally:
        print("\x1b[?25h\x1b[?1049l", end="", flush=True)


if __name__ == "__main__":
    main()
