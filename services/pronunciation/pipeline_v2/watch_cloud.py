"""Read-only progress for V2 cloud folders. Never writes to a queue.

    pipeline_v2/watch-cloud                 newest export, rehearsal folders
    pipeline_v2/watch-cloud --scope full    newest export, full folders
"""

import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

CLOUD = Path(__file__).resolve().parents[3] / "outputs/pronunciation-v2/cloud"
NAMES = {"ja": "Japanese", "pt": "Portuguese", "ar": "Arabic", "ko": "Korean"}
STAGES = {
    "launch": "starting",
    "loading": "loading model",
    "testing": "speed test",
    "recheck": "speed test",
    "active": "rendering",
    "draining": "finishing",
}
CODES = {"green": "32", "yellow": "33", "red": "31", "cyan": "36", "dim": "2", "bold": "1", "": ""}
COLOR = sys.stdout.isatty() and os.getenv("TERM") != "dumb" and "NO_COLOR" not in os.environ


def paint(text, color):
    return f"\033[{CODES[color]}m{text}\033[0m" if COLOR and CODES[color] else text


def processes():
    done = subprocess.run(["ps", "-axwwo", "command"], capture_output=True, text=True)
    return [line for line in done.stdout.splitlines() if "pipeline_v2.cloud" in line]


def running(commands, action, folder):
    return any(f"pipeline_v2.cloud {action} {folder} " in c + " " for c in commands)


def option(commands, folder, name):
    """Read a limit from the running controller's own command line."""
    for command in commands:
        words = command.split()
        if f"pipeline_v2.cloud run {folder} " in command + " " and name in words[:-1]:
            return float(words[words.index(name) + 1])
    return None


def read(folder, commands):
    path = folder / "queue.db"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        jobs = Counter()
        for kind, state, n in db.execute("select kind,state,count(*) from jobs group by 1,2"):
            jobs[kind, state] = n
        checks = dict(db.execute("select verdict,count(*) from checks group by 1"))
        unchecked = db.execute(
            """select count(*) from jobs j where j.state='accepted' and j.kind='passage'
            and not exists(select 1 from checks c where c.job=j.id and c.sha=j.sha)"""
        ).fetchone()[0]
        # Sentences the check sent back keep this reason until re-recorded.
        rejected, requeued = db.execute(
            """select count(*),coalesce(sum(state!='quarantine'),0) from jobs
            where kind='passage' and state!='accepted' and reason='omitted words'"""
        ).fetchone()
        workers = Counter(
            stage
            for (stage,) in db.execute(
                "select stage from workers where stage!='retired' and id!='preflight'"
            )
        )
        failures = Counter(
            dict(db.execute("select reason,count(*) from failures group by 1"))
        )
        now = time.time()
        cost, start, stop = db.execute(
            """select coalesce(sum(rate*(coalesce(stop,?)-start)/3600),0),min(start),
            max(coalesce(stop,?)) from charges""",
            (now, now),
        ).fetchone()
        launched = db.execute("select 1 from meta where key='image'").fetchone()
        opened = db.execute("select count(*) from charges where stop is null").fetchone()[0]
        working, chars_rate, words_rate = db.execute(
            """select count(*),coalesce(sum(passrate),0),coalesce(sum(wordrate),0)
            from workers where stage='active'"""
        ).fetchone()
        left = dict(
            db.execute(
                """select kind,case kind when 'word' then count(*) else sum(size) end
                from jobs where state in ('pending','leased') group by 1"""
            )
        )
        flagged = sorted({v for (v,) in db.execute("select value from meta where key like 'probe-flag:%'")})
        scale = db.execute("select value from meta where key='audio_per_char'").fetchone()
        speeds = [
            rate * float(scale[0])
            for (rate,) in db.execute(
                "select passrate from workers where passrate is not null order by passrate desc"
            )
        ] if scale else []
    total = sum(jobs.values())
    accepted = sum(n for (_, state), n in jobs.items() if state == "accepted")
    quarantined = sum(n for (_, state), n in jobs.items() if state == "quarantine")

    passed = jobs["passage", "accepted"] - unchecked
    checking = running(commands, "check", folder)

    if checking:
        status = "checking for skipped words", "cyan"
    elif running(commands, "run", folder):
        stage = next((s for s in ("active", "draining", "testing", "recheck", "loading", "launch") if workers[s]), None)
        status = (STAGES.get(stage, "preparing"), "cyan")
    elif total and accepted + quarantined == total and not unchecked:
        status = ("done, with held items", "yellow") if quarantined else ("done", "green")
    elif not launched:
        status = "waiting", "dim"
    elif requeued and not unchecked and accepted + quarantined + requeued == total:
        status = f"{requeued:,} to re-record", "yellow"
    elif total and accepted + quarantined == total:
        status = "rendered, word check not finished", "yellow"
    else:
        status = "stopped before finishing", "red"
    return {
        "status": status,
        "jobs": jobs,
        "total": total,
        "finished": accepted + quarantined,
        "quarantined": quarantined,
        "checking": checking,
        "checked": passed + rejected,
        "checkable": passed + rejected + unchecked,
        "started": bool(checks) or checking,
        "rejected": rejected,
        "requeued": requeued,
        "workers": workers,
        "failures": failures,
        "speeds": speeds,
        "flagged": flagged,
        "cost": cost,
        "minutes": (stop - start) / 60 if start else 0,
        "open": opened,
        "working": working,
        "left": left,
        "rates": {"passage": chars_rate, "word": words_rate},
        "live": running(commands, "run", folder),
        "budget": option(commands, folder, "--budget"),
        "cap": option(commands, folder, "--candidates"),
        "target": option(commands, folder, "--slots"),
    }


def remaining(data):
    """Seconds of rendering left at the working GPUs' speed-test rates."""
    seconds = 0
    for kind, amount in data["left"].items():
        if amount and not data["rates"][kind]:
            return None
        seconds += amount / data["rates"][kind] if amount else 0
    return seconds


class Panel:
    def __init__(self, columns):
        self.width = max(30, min(96, columns - 1) - 4)
        self.out = []

    def rule(self, left="├", right="┤"):
        self.out.append(paint(left + "─" * (self.width + 2) + right, "dim"))

    def line(self, a, b="", left="", right=None):
        """Text on the left, value aligned right. Colors may differ per side."""
        a = a[: self.width - (len(b) + 1 if b else 0)]
        b = b[: self.width - len(a)]
        gap = " " * (self.width - len(a) - len(b))
        edge = paint("│", "dim")
        self.out.append(f"{edge} {paint(a, left)}{gap}{paint(b, left if right is None else right)} {edge}")

    def bar(self, done, total):
        filled = int(self.width * done / total) if total else 0
        edge = paint("│", "dim")
        self.out.append(f"{edge} {paint('█' * filled, 'cyan')}{paint('░' * (self.width - filled), 'dim')} {edge}")


def share(done, total):
    return f"{done / total if total else 0:.1%}"


def draw(folders, results, columns, compact, interval, live):
    ready = [d for _, d in results if d]
    done, total = sum(d["finished"] for d in ready), sum(d["total"] for d in ready)
    panel = Panel(columns)
    if any(d["live"] for d in ready):
        title, tone = "RUNNING", "cyan"
    elif any(d["status"][0].startswith("checking") for d in ready):
        title, tone = "CHECKING", "cyan"
    elif ready and all(d["status"][0].startswith("done") for d in ready):
        title, tone = "COMPLETE", "green"
    elif total and done == total:
        title, tone = "RENDERED", "yellow"
    elif any(d["requeued"] for d in ready) and all(d["status"][0].endswith(("to re-record", "held items", "done")) for d in ready):
        title, tone = "RE-RECORD", "yellow"
    elif all(d["status"][0] == "waiting" for d in ready):
        title, tone = "WAITING", "dim"
    else:
        title, tone = "STOPPED", "red"
    panel.rule("╭", "╮")
    panel.line("V2 PRONUNCIATION RUN", title, "cyan", tone)
    panel.line(f"queue {folders[0].parents[1].name} · {folders[0].name}", "", "dim")
    panel.rule()
    panel.line(f"{done:,} / {total:,} recordings", share(done, total), "bold")
    panel.bar(done, total)
    checked, checkable = sum(d["checked"] for d in ready), sum(d["checkable"] for d in ready)
    checking = any(d["started"] for d in ready)
    if checking:
        panel.line(f"Word check: {checked:,} / {checkable:,} sentences", share(checked, checkable), "bold")
        panel.bar(checked, checkable)
    panel.rule()
    for folder, data in results:
        name = NAMES.get(folder.parent.name, folder.parent.name)
        if not data:
            panel.line(name, "queue busy, retrying", "bold", "dim")
            continue
        label, color = data["status"]
        # Once a check has started, each language's bar follows the check.
        part, whole = (data["checked"], data["checkable"]) if data["started"] else (data["finished"], data["total"])
        if data["started"] and not data["checking"] and part == whole and not data["requeued"]:
            label, color = "word check done", "green"
        elif data["started"] and not data["checking"] and part < whole:
            label, color = "word check stopped", "red"
        panel.line(f"{name} · {label}", share(part, whole), color if color != "dim" else "bold")
        if not compact:
            panel.bar(part, whole)
        if data["started"]:
            note = f"  checked {part:,} / {whole:,} · skipped words {data['rejected']:,}"
            panel.line(note, "", "yellow" if data["rejected"] else "dim")
            continue
        parts = []
        for kind, word in (("word", "words"), ("passage", "sentences")):
            count = sum(n for (k, _), n in data["jobs"].items() if k == kind)
            parts.append(f"{word} {data['jobs'][kind, 'accepted']:,} / {count:,}")
        panel.line("  " + " · ".join(parts), "", "dim")
    panel.rule()
    states = Counter()
    for data in ready:
        for (_, state), n in data["jobs"].items():
            states[state] += n
    held = states["quarantine"]
    if compact:
        panel.line(f"Accepted {states['accepted']:,} · generating {states['leased']:,} · held or failed {held:,}", "", "red" if held else "")
    else:
        panel.line("Accepted", f"{states['accepted']:,}", "green")
        panel.line("Generating now", f"{states['leased']:,}", "cyan")
        panel.line("Waiting", f"{states['pending']:,}")
        panel.line("Held or failed", f"{held:,}", "red" if held else "dim")
    retries = Counter()
    for data in ready:
        retries.update(data["failures"])
    if retries:
        panel.line("Retries: " + ", ".join(f"{n}× {r}" for r, n in retries.most_common(3)), "", "yellow")
    rejected = sum(d["rejected"] for d in ready)
    if checking:
        panel.line("Rejected for skipped words", f"{rejected:,}", "yellow" if rejected else "green")
    panel.rule()
    opened = sum(d["open"] for d in ready)
    caps = sum(d["cap"] or 0 for d in ready)
    panel.line("Containers open", f"{opened} of {caps:.0f} max" if caps else str(opened), "bold")
    if not compact:
        panel.line(f"  {'':<12}{'working':>9}{'starting':>10}{'target':>8}", "audio/s per GPU", "dim")
        for folder, data in results:
            if not data:
                continue
            speeds = data["speeds"][: data["working"]]
            speed = f"{min(speeds):.1f}–{max(speeds):.1f}" if len(speeds) > 1 else f"{speeds[0]:.1f}" if speeds else "–"
            target = f"{data['target']:.0f}" if data["target"] else "–"
            row = f"  {NAMES.get(folder.parent.name, '?'):<12}{data['working']:>9}{data['open'] - data['working']:>10}{target:>8}"
            panel.line(row, speed, "green" if data["working"] else "cyan" if data["open"] else "dim")
    panel.rule()
    cost = sum(d["cost"] for d in ready)
    budget = sum(d["budget"] or 0 for d in ready)
    every = all(d["budget"] for d in ready if d["live"]) and all(d["live"] for d in ready)
    money = f"${cost:.2f} of ${budget:.0f}" if budget and every else f"${cost:.2f}"
    panel.line("Spent (at most)", money, "yellow" if every and budget and cost > 0.8 * budget else "")
    if title == "RUNNING":
        times = [remaining(d) for d in ready if d["live"]]
        if times and all(t is not None for t in times):
            when = time.strftime("%a %I:%M %p", time.localtime(time.time() + max(times)))
            panel.line("Est. finish (speed-test rates)", when, "", "cyan")
        else:
            panel.line("Est. finish", "once every language renders", "dim")
    for folder, data in results:
        if data and data["flagged"] and not compact:
            panel.line(f"{NAMES.get(folder.parent.name)}: speed-test word allowed despite flag", "", "dim")
    panel.rule()
    note = f"{interval:g}s refresh · Ctrl+C quit" if live else "snapshot"
    panel.line(time.strftime("%Y-%m-%d %H:%M:%S"), note, "dim")
    panel.rule("╰", "╯")
    return "\n".join(panel.out)


def latest(scope, order):
    queues = [p for p in CLOUD.iterdir() if any(p.glob(f"*/{scope}/queue.db"))]
    if not queues:
        raise SystemExit(f"No exported {scope} folders under {CLOUD}")
    queue = max(queues, key=lambda p: p.stat().st_mtime)
    return [queue / lang / scope for lang in order if (queue / lang / scope / "queue.db").exists()]


def screen(folders, size, interval, live):
    commands = processes()
    results = []
    for folder in folders:
        try:
            results.append((folder, read(folder, commands)))
        except sqlite3.OperationalError:
            results.append((folder, None))
    text = draw(folders, results, size.columns, False, interval, live)
    if live and text.count("\n") + 2 > size.lines:
        text = draw(folders, results, size.columns, True, interval, live)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folders", nargs="*", type=Path, help="cloud folders; default is the newest export")
    parser.add_argument("--scope", choices=["rehearsal", "full"], default="rehearsal")
    parser.add_argument("--langs", default="ar,ja,ko,pt", help="order, for the default folders")
    parser.add_argument("--interval", type=float, default=5)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    folders = [f.resolve() for f in args.folders] or latest(args.scope, args.langs.split(","))
    live = sys.stdout.isatty() and not args.once
    try:
        if live:
            print("\033[2J", end="")
        while True:
            text = screen(folders, shutil.get_terminal_size((80, 60)), args.interval, live)
            if not live:
                print(text)
                return
            # Redraw over the old frame so a remote terminal does not flicker.
            print("\033[H" + text.replace("\n", "\033[K\n") + "\033[K\033[J", end="", flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
