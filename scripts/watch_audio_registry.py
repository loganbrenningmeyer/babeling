"""Read-only terminal dashboard for process_selection.py --all."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "outputs/audio-registry/consolidated/processed"
HEADER = re.compile(r"^Batch ([a-f0-9]+) recipe ([a-f0-9]+) pages (\d+)$", re.M)


def duration(seconds):
    minutes, seconds = divmod(int(max(0, seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02}m" if hours else f"{minutes}m {seconds:02}s"


def worker():
    # Identify the process holding this output directory's lock.
    ids = subprocess.run(["lsof", "-t", str(ROOT / "worker.lock")],
                         capture_output=True, text=True).stdout.split()
    for pid in ids:
        fields = subprocess.run(
            ["ps", "-p", pid, "-o", "etime=,%cpu=,rss=,command="],
            capture_output=True, text=True,
        ).stdout.split(maxsplit=3)
        if len(fields) == 4 and "process_selection.py" in fields[3]:
            return (f"PID {pid}   uptime {fields[0]}   CPU {fields[1]}%   "
                    f"RSS {int(fields[2])/1024:,.0f} MiB")
    return "No processing worker detected"


def snapshot(cache):
    log = (ROOT / "run.log").read_text(errors="replace")
    header = next(reversed(list(HEADER.finditer(log))), None)
    if not header:
        return "Waiting for batch header"
    batch, recipe, count = header.groups()
    total = int(count)
    times = []
    for path in (ROOT / batch).glob("*.json"):
        stat = path.stat()
        stamp = (stat.st_ino, stat.st_mtime_ns)
        if path not in cache or cache[path][0] != stamp:
            # The worker atomically publishes compact JSON with recipe first.
            with path.open("rb") as file:
                match = re.match(rb'\{"recipe":"([a-f0-9]+)"', file.read(128))
            cache[path] = stamp, match[1].decode() if match else None
        if cache[path][1] == recipe:
            times.append(stat.st_mtime)

    now = time.time()
    done = len(times)
    left = total - done
    filled = min(32, done * 32 // total)
    proc = worker()
    free = shutil.disk_usage(ROOT).free / 1024**3
    lines = [
        f"Audio registry   {time.strftime('%H:%M:%S')}   batch {batch[:10]}   recipe {recipe[:10]}",
        proc,
        f"Disk free {free:.1f} GiB   worker stops at 12 GiB",
        "",
        f"[{'#'*filled}{'-'*(32-filled)}] {done/total:.2%}   {done:,}/{total:,} pages   {left:,} left",
    ]
    if times:
        age = now - max(times)
        lines.append(f"Last page saved {duration(age)} ago")
        for window in (600, 3600):
            elapsed = min(window, now - min(times))
            # Exclude the first save when it establishes the start of the interval.
            n = sum(t > now - window for t in times) - int(elapsed < window)
            if elapsed > 0 and n > 0:
                rate = n * 3600 / elapsed
                eta = duration(left * 3600 / rate) if left > 0 and proc.startswith("PID") else "—"
                lines.append(f"Past {duration(elapsed):>8}   {rate:7.1f} pages/h   estimated remaining {eta}")
                if elapsed < window:
                    break
    quality = ROOT / "quality.json"
    if quality.exists():
        report = json.loads(quality.read_bytes())
        if report["batch"] == batch:
            lines.extend(["", "Batch quality • all recipes", report["status"]])
    tail = log[header.end():].strip().splitlines()
    lines.extend(["", "Latest worker output", *tail[-3:]])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=float, default=10, help="refresh seconds")
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("interval must be positive")
    cache = {}
    while True:
        output = snapshot(cache)
        if sys.stdout.isatty() and not args.once:
            print("\033[H\033[2J", end="")
        print(output, flush=True)
        if args.once:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
