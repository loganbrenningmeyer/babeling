#!/usr/bin/env python3
"""Watch the 50-book EPUB catalog in a read-only, full-screen terminal dashboard."""
import argparse
import curses
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "work/catalog-50-proposed"
SUMMARY = re.compile(r"Elapsed (.+?)\s+Books (\d+)/(\d+)\s+Translated ([\d,]+)/([\d,]+)\s+Aligned ([\d,]+)/([\d,]+)")
ROW = re.compile(r"^(\S+)\s+(\d+)/(\d+)\s+(\d+)/(\d+)\s+(?:(\d+)/(\d+)|–)\s+(Translating|Aligning|Complete|Waiting)\s*$")


@dataclass
class Row:
    title: str
    translated: int
    total: int
    aligned: int
    align_total: int
    batch_done: int
    batch_size: int
    stage: str
    detail: str = ""
    aligning: int = 0
    heartbeat: float = 0
    last_poll: float = 0
    activity: float = 0


class Reports:
    """Consume the running coordinator's existing text snapshots incrementally."""
    def __init__(self, names):
        self.names = names
        self.summary = None
        self.rows = []
        self.pending = None
        self.error = False
        self.preparing = ""
        self.offset = 0
        self.inode = None

    def read(self, path):
        with path.open('rb') as log:
            stat = path.stat()
            if self.inode != stat.st_ino or stat.st_size < self.offset:
                self.__init__(self.names)
                self.inode = stat.st_ino
            log.seek(self.offset)
            for raw in log:
                if not raw.endswith(b'\n'):
                    break
                self.offset += len(raw)
                line = raw.decode(errors='replace').rstrip()
                m = SUMMARY.match(line)
                prep = re.match(r"^\[[^]]+\] Preparing (\d+)/(\d+)\s+(\S+)", line)
                if prep:
                    self.preparing = f"Preparing {prep[1]}/{prep[2]}  {prep[3]}"
                    self.error = False
                    self.summary, self.rows, self.pending = None, [], None
                elif m:
                    self.preparing = ""
                    runtime, *values = m.groups()
                    self.pending = (runtime, *(int(n.replace(',', '')) for n in values))
                    self.next_rows = []
                elif line.startswith("Traceback (most recent call last)"):
                    self.error = True
                elif self.pending and (m := ROW.match(line)):
                    slug, *numbers, stage = m.groups()
                    if slug.endswith("…"):
                        matches = [s for s in self.names if s.startswith(slug[:-1])]
                        if len(matches) == 1:
                            slug = matches[0]
                    self.next_rows.append(Row(self.names.get(slug, slug), *(int(n or 0) for n in numbers), stage))
                elif self.pending and line.startswith("¹ Requests") and len(self.next_rows) == self.pending[2]:
                    previous = {r.title: r.aligned for r in self.rows}
                    for row in self.next_rows:
                        if row.stage == "Translating" and row.aligned > previous.get(row.title, row.aligned):
                            row.stage = "Trans+align"
                    self.summary, self.rows = self.pending, self.next_rows
                    self.pending = None


def live_row(title, data):
    phase = data["phase"]
    if data["complete"]:
        stage = "Complete"
    elif phase:
        stage = phase.split()[0]
        if stage == "Accepted":
            stage = "Collecting"
    elif data["aligning"]:
        stage = "Trans+align" if data["batch_size"] else "Aligning"
    else:
        stage = "Translating" if data["batch_size"] else "Waiting"
    return Row(title, data["translated"], data["total"], data["aligned"], data["align_total"],
               data["batch_done"], data["batch_size"], stage, phase if stage != "Complete" else "",
               data["aligning"], data["heartbeat"], data["last_poll"], data["activity"])


def age(timestamp):
    if not timestamp:
        return "—"
    seconds = max(0, int(time.time() - timestamp))
    return f"{seconds}s" if seconds < 60 else f"{seconds // 60}m {seconds % 60}s"


def coordinator_runtimes():
    runtimes = {}
    processes = subprocess.run(['ps', '-axo', 'etime=,command='], capture_output=True, text=True, check=True)
    for line in processes.stdout.splitlines():
        parts = line.split()
        if len(parts) < 3 or not Path(parts[1]).name.startswith('python'):
            continue
        if any(Path(arg).name == 'parallel_catalog.py' for arg in parts) and '--output' in parts:
            output = Path(parts[parts.index('--output') + 1])
            runtimes[(ROOT / output).resolve()] = parts[0]
        elif any(Path(arg).name == 'parser_backfill.py' for arg in parts) and 'run' in parts:
            runtimes[ROOT / 'work/catalog-parser-backfill-v2/bundles'] = parts[0]
        elif any(Path(arg).name == 'existing_catalog_backfill.py' for arg in parts) and 'run' in parts:
            runtimes[ROOT / 'work/catalog-existing-backfill/bundles'] = parts[0]
        elif any(Path(arg).name == 'resume_expansion20b.py' for arg in parts) and 'run' in parts:
            runtimes[ROOT / 'work/expansion20b/bundles'] = parts[0]
        elif any(Path(arg).name == 'expand_catalog.py' for arg in parts) and 'run' in parts:
            folder = 'expansion20b' if '--second20' in parts else 'expansion20' if '--first20' in parts else 'expansion40'
            runtimes[ROOT / 'work' / folder / 'bundles'] = parts[0]
    return runtimes


def meter(label, done, total, width):
    pct = done / total if total else 0
    value = f"{done:,}/{total:,}  {pct:5.1%}"
    length = min(36, width - len(value) - 18)
    if length < 3:
        return f"{label:<12} {value}"
    filled = min(length, int(length * pct))
    return f"{label:<12} [{'#' * filled}{'-' * (length - filled)}]  {value}"


STAGES = ("Trans+align", "Aligning", "Translating", "Waiting", "Complete",
          "Collecting", "Validating", "Repairing", "Reviewing", "Held")


def palette():
    colors = {}
    if curses.has_colors():
        try:
            curses.use_default_colors()
            background = -1
        except curses.error:
            background = curses.COLOR_BLACK
        for i, (stage, color) in enumerate(zip(STAGES, (
            curses.COLOR_MAGENTA, curses.COLOR_YELLOW, curses.COLOR_CYAN,
            curses.COLOR_WHITE, curses.COLOR_GREEN, curses.COLOR_CYAN, curses.COLOR_BLUE,
            curses.COLOR_MAGENTA, curses.COLOR_YELLOW, curses.COLOR_RED,
        )), 1):
            if i < curses.COLOR_PAIRS:
                curses.init_pair(i, color, background)
                colors[stage] = curses.color_pair(i)
    return colors


def catalog_sources():
    roster = json.loads((RUN / "catalog-50.json").read_text())
    names = {b["id"]: b.get("title") or b["id"].replace("-", " ").title() for b in roster}
    replacement = {b["id"] for b in json.loads((RUN / "replacement-selection.json").read_text())}
    baseline = []
    for book in roster:
        folder = ROOT / book["bundle"]
        manifest = json.loads((folder / "manifest.json").read_text())
        total = manifest["pages"] * len(manifest["pairs"])
        complete = (folder / "complete.json").exists()
        count = total if complete else 0
        baseline.append(Row(names[book["id"]], count, total, count, total, 0, 0,
                            "Complete" if complete else "Waiting"))
    return baseline, Reports({k:v for k,v in names.items() if k not in replacement}), Reports(
        {k:v for k,v in names.items() if k in replacement})


def backfill_sources():
    release = ROOT / "work/catalog-translation-audit/full-50-nFpApL/six-book-release/release-selection.json"
    baseline = []
    names = {}
    for book in json.loads(release.read_text()):
        manifest = json.loads((ROOT / book["bundle"] / "manifest.json").read_text())
        wanted = {"en", "es", "fr", "de", "it"} - {manifest["source"]}
        existing = {target for source, target in manifest["pairs"] if source == manifest["source"]}
        total = manifest["pages"] * len(wanted - existing)
        if total:
            title = book.get("title") or book["id"]
            names[book["id"]] = title
            baseline.append(Row(title, 0, total, 0, total, 0, 0, "Waiting"))
    return baseline, Reports(names)


def dashboard(screen, backfill=False, migration=False, expansion=False):
    if expansion:
        run = ROOT / ("work/expansion20b" if expansion == "second" else "work/expansion20" if expansion == 20 else "work/expansion40")
        baseline = []
        names = {}
        for item in json.loads((run / "selection.json").read_text()):
            slug = item["id"]
            names[slug] = slug.replace("-", " ").title()
            manifest = json.loads((run / "bundles" / slug / "manifest.json").read_text())
            pages = manifest["pages"]
            baseline.append(Row(names[slug], 0, pages * 4, 0, pages * 10, 0, 0, "Waiting"))
        main = Reports(names)
        sources = [(main, "run.log", "bundles", "Coordinator")]
    elif migration:
        run = ROOT / "work/catalog-parser-backfill-v2"
        pairs = json.loads((run / "reconciliation.json").read_text())
        names = {r["book"]: r["title"] for r in pairs}
        baseline = []
        for slug, title in names.items():
            targets = [r for r in pairs if r["book"] == slug]
            total = sum(r["pages"] for r in targets)
            translated = sum(r["pages"]-r["translate"]-r["review"]-r["held"] for r in targets)
            aligned = sum(r["pages"]-r["align"]-r["conditional_align"] for r in targets)
            baseline.append(Row(title,translated,total,aligned,total,0,0,"Waiting"))
        main = Reports(names)
        sources = [(main,"run.log","bundles","Coordinator")]
    elif backfill:
        run = ROOT / "work/catalog-existing-backfill"
        baseline, main = backfill_sources()
        sources = [(main, "run.log", "bundles", "Coordinator")]
    else:
        run = RUN
        baseline, main, replacement = catalog_sources()
        sources = [(main, "run.log", "bundles", "Main"),
                   (replacement, "replacement.log", "carryover-bundles", "Replacement")]
    colors = palette()
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    screen.keypad(True)
    screen.timeout(1000)
    offset = 0
    filters = ("All", "Active", "Translating", "Aligning", "Complete")
    selected = 0
    next_check = 0
    while True:
        for report, log, _, _ in sources:
            if (run / log).exists():
                report.read(run / log)
        if time.monotonic() >= next_check:
            runtimes = coordinator_runtimes()
            next_check = time.monotonic() + 5
        height, width = screen.getmaxyx()
        screen.erase()

        def put(y, message, attr=0):
            if 0 <= y < height and width > 1:
                screen.addnstr(y, 0, message, width - 1, attr)

        by_title = {r.title:r for r in baseline}
        for report, _, _, _ in sources:
            for row in report.rows:
                by_title[row.title] = row
        for report, _, directory, _ in sources:
            for slug, title in report.names.items():
                try:
                    data = json.loads((run / directory / slug / ".watch-progress.json").read_text())
                except FileNotFoundError:
                    continue
                by_title[title] = live_row(title, data)
        all_rows = sorted(by_title.values(), key=lambda r: (STAGES.index(r.stage), r.title.casefold()))
        finished = sum(r.stage == "Complete" for r in all_rows)
        problems = []
        for report, log, directory, label in sources:
            complete = report.summary and report.summary[1] == report.summary[2]
            if (backfill or migration or expansion) and not (run / log).exists() and run / directory not in runtimes and not any(r.heartbeat for r in all_rows):
                problems.append("Awaiting run log")
            elif not complete and run / directory not in runtimes:
                problems.append(label + (" error" if report.error else " stopped"))
        status = "Build complete" if finished == len(all_rows) else ", ".join(problems) or "Running"
        runtime = runtimes.get(run / "bundles") or (main.summary[0] if main.summary else "—")
        heading = "CATALOG EXPANSION" if expansion else "CORRECTED CATALOG" if migration else "EXISTING CATALOG BACKFILL" if backfill else "EPUB CATALOG"
        if expansion == "second":
            heading += " · SECOND 20"
        put(0, f"{heading}   {status}   |   Runtime {runtime}", curses.A_BOLD)
        live = [r for r in all_rows if r.heartbeat]
        if live:
            heartbeat = max(r.heartbeat for r in live)
            detail = f"Heartbeat {age(heartbeat)} ago   |   Last activity {age(max(r.activity for r in live))} ago"
            poll = max(r.last_poll for r in live)
            if poll:
                detail += f"   |   Last batch poll {age(poll)} ago"
            put(1, detail, curses.A_BOLD if time.time() - heartbeat > 20 else curses.A_DIM)
        else:
            put(1, main.preparing or "Waiting for live progress; showing available log counts", curses.A_DIM)
        for y, label, done, total, stage in [
            (2, "Books ready", finished, len(all_rows), "Complete"),
            (3, "Accepted", sum(r.translated for r in all_rows), sum(r.total for r in all_rows), "Translating"),
            (4, "Alignments", sum(r.aligned for r in all_rows), sum(r.align_total for r in all_rows), "Aligning"),
        ]:
            put(y, meter(label, done, total, width), colors.get(stage,0))
        remote_done = sum(r.batch_done for r in all_rows)
        remote_total = sum(r.batch_size for r in all_rows)
        workers = sum(r.aligning for r in live)
        put(5, f"OpenAI active batches: {remote_done:,}/{remote_total:,} requests completed   |   Aligning now: {workers}" if live else
            f"OpenAI active batches: {remote_done:,}/{remote_total:,} requests completed", curses.A_DIM)
        view = filters[selected]
        rows = [r for r in all_rows if view == "All" or r.stage == view
                or (view == "Active" and r.stage != "Complete")
                or (r.stage == "Trans+align" and view in ("Translating", "Aligning"))]
        page = max(1, height - 10)
        offset = min(max(0, offset), max(0, len(rows) - page))
        visible = f"{offset+1}–{min(offset+page,len(rows))} of {len(rows)}" if rows else "0 books"
        put(6, f"{view} books   {visible}", curses.A_BOLD)
        wide = width >= 80
        name_width = max(6, min(65, width - (50 if wide else 27)))

        def columns(stage, name, trans, align, batch):
            name = name if len(name) <= name_width else name[:name_width-1] + "…"
            prefix = f"{stage:<11} {name:<{name_width}}"
            return (f"{prefix} {trans:>11} {align:>11} {batch:>11}" if wide else
                    f"{prefix} {trans:>6} {align:>6}")

        put(7, columns("Stage", "Book", "Translated" if wide else "Trans", "Aligned", "Batch"), curses.A_REVERSE)
        for y, r in enumerate(rows[offset:offset+page], 8):
            trans = f"{r.translated}/{r.total}" if wide else f"{r.translated/r.total:.0%}"
            align = f"{r.aligned}/{r.align_total}" if wide else f"{r.aligned/r.align_total:.0%}"
            batch = f"{r.batch_done}/{r.batch_size}" if r.batch_size else "–"
            name = r.title
            if r.detail and " " in r.detail:
                name = f"[{r.detail.split(' ', 1)[1]}] {name}"
            put(y, columns(r.stage,name,trans,align,batch))
            put(y, r.stage, colors.get(r.stage,0) | curses.A_BOLD)
        put(height-1, "f filter   ↑↓ scroll   PgUp/PgDn page   q quit", curses.A_DIM)
        screen.refresh()
        key = screen.getch()
        if key in (ord('q'), ord('Q'), 27):
            return
        if key in (ord('f'), ord('F')):
            selected, offset = (selected + 1) % len(filters), 0
        elif key in (ord('a'), ord('A')):
            selected, offset = (0 if selected == 1 else 1), 0
        elif key in (curses.KEY_DOWN, ord('j')):
            offset += 1
        elif key in (curses.KEY_UP, ord('k')):
            offset -= 1
        elif key in (curses.KEY_NPAGE, ord(' ')):
            offset += page
        elif key == curses.KEY_PPAGE:
            offset -= page
        elif key == curses.KEY_HOME:
            offset = 0
        elif key == curses.KEY_END:
            offset = len(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--second20", dest="expansion", action="store_const", const="second")
    group.add_argument("--expansion20", dest="expansion", action="store_const", const=20, help="Watch the first 20 books")
    group.add_argument("--expansion", action="store_const", const=40, help="Watch the 40-book all-pairs expansion")
    parser.add_argument("--backfill", action="store_true", help="Watch missing pairs for the published 50 titles")
    parser.add_argument("--migration", action="store_true", help="Watch the corrected 50-book, 200-pair build")
    args = parser.parse_args()
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("Run this dashboard in an interactive terminal.")
    try:
        curses.wrapper(dashboard, args.backfill, args.migration, args.expansion)
    except KeyboardInterrupt:
        pass
