"""Shared read-only terminal view. Keep data collection independent of redraws."""

import contextlib
import curses
import json
import os
import sqlite3
import sys
import time


def elapsed(seconds):
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60:02}s"
    return f"{seconds // 3600}h {seconds // 60 % 60:02}m"


def tone(status):
    status = status.lower()
    if status in {"complete", "completed", "imported", "verified receipts", "active"}:
        return "good"
    if status in {
        "failed",
        "cancelled",
        "expired",
        "stopped",
        "review required",
        "read error",
    }:
        return "bad"
    if status in {"paused", "stale update", "stale", "draining", "cancelling"}:
        return "warn"
    if status in {"retired", "waiting", "staged"}:
        return "dim"
    return "live"


class View:
    def __init__(self, name, state):
        self.state = state
        self.header = [
            (state, tone(state)),
            ("  " + name, "bold"),
            ("  " + time.strftime("%H:%M:%S"), "dim"),
        ]
        self.rows = []

    def line(self, text, style=""):
        self.rows.append([(text, style)])

    def section(self, label):
        self.line("")
        self.line(label.upper(), "heading")

    def metrics(self, *items):
        self.rows.append(
            [(item, "") if isinstance(item, str) else item for item in items]
        )

    def table_header(self, text):
        self.table_row([(text, "columns")], [])

    def table_row(self, cells, compact):
        """Switch from aligned columns to labeled values on narrow screens."""

        def render(width):
            return cells if width >= 76 else compact

        self.rows.append(render)

    def counts(self, counts):
        self.metrics(
            *[
                (f"{n:,} {s.replace('_', ' ')}", tone(s))
                for s, n in sorted(counts.items())
            ]
            or ["None yet"]
        )

    def progress(self, label, count, total, style="live"):
        def render(width):
            ratio = count / total if total else 0
            pct = f"{ratio:7.2%}" if total else "      —"
            numbers = f"{count:>9,} / {total:,}"
            size = min(40, width - 14 - len(numbers) - len(pct) - 4)
            row = [(f"{label:<14}", "bold")]
            if size >= 6:
                filled = max(0, min(size, int(size * ratio)))
                row += [("█" * filled, style), ("░" * (size - filled) + "  ", "dim")]
            return row + [(pct, style), ("  " + numbers, "")]

        self.rows.append(render)

    def layout(self, width):
        # Each span is (text, style). Wrap whole metrics when possible.
        for row in [self.header, *self.rows]:
            if callable(row):
                row = row(width)
                if not row:
                    continue
            else:
                row = [
                    (("   " if i and row is not self.header else "") + text, style)
                    for i, (text, style) in enumerate(row)
                ]
            line = []
            used = 0
            for text, style in row:
                if used and used + len(text) > width:
                    yield line
                    line, used = [], 0
                    text = text.lstrip()
                while len(text) > width:
                    cut = text.rfind(" ", 1, width + 1)
                    if cut <= width // 2:
                        cut = width
                    yield [(text[:cut], style)]
                    text = text[cut:].lstrip()
                line.append((text, style))
                used += len(text)
            yield line


def palette():
    styles = {"bold": curses.A_BOLD, "dim": curses.A_DIM, "columns": curses.A_DIM}
    colors = {
        "heading": curses.COLOR_CYAN,
        "live": curses.COLOR_CYAN,
        "good": curses.COLOR_GREEN,
        "warn": curses.COLOR_YELLOW,
        "bad": curses.COLOR_RED,
    }
    for key in colors:
        styles[key] = curses.A_BOLD
    if curses.has_colors() and "NO_COLOR" not in os.environ:
        with contextlib.suppress(curses.error):
            curses.use_default_colors()
            for i, (key, color) in enumerate(colors.items(), 1):
                curses.init_pair(i, color, -1)
                styles[key] |= curses.color_pair(i)
    return styles


def dashboard(screen, read, interval, stop):
    with contextlib.suppress(curses.error):
        curses.curs_set(0)
    styles = palette()
    offset = due = 0
    while True:
        if time.monotonic() >= due:
            try:
                view = read()
            except (OSError, sqlite3.Error, json.JSONDecodeError, KeyError) as exc:
                view = View("Retrying on next refresh", "READ ERROR")
                view.line(str(exc), "warn")
            if view.state in stop:
                return view
            due = time.monotonic() + interval
        height, columns = screen.getmaxyx()
        width = max(1, columns - 1)
        lines = list(view.layout(width))
        page = max(1, height - 2)
        offset = min(max(0, offset), max(0, len(lines) - page))
        # Keep column labels visible when scrolling through a long table.
        pinned = [lines[0]]
        if (
            page > 2
            and offset
            and lines[1 + offset][0][0]
            and lines[1 + offset][0][1] != "heading"
        ):
            for row in reversed(lines[1 : offset + 1]):
                if row[0][1] == "heading":
                    break
                if row[0][1] == "columns":
                    pinned.append(row)
                    page -= 1
                    break
        offset = min(offset, max(0, len(lines) - 1 - page))
        visible = pinned + lines[1 + offset : 1 + offset + page]
        screen.erase()
        for y, row in enumerate(visible[:height]):
            x = 0
            for text, style in row:
                if text and x < width:
                    screen.addnstr(y, x, text, width - x, styles.get(style, 0))
                    x += len(text)
        if height > 1:
            footer = f"q quit   r refresh   {interval}s"
            if len(lines) > page + 1:
                footer += f"   {offset + 1}–{offset + page}/{len(lines) - 1}   ↑↓ scroll   PgUp/PgDn"
            screen.addnstr(height - 1, 0, footer, width, styles["dim"])
        screen.refresh()
        screen.timeout(max(1, int((due - time.monotonic()) * 1000)))
        key = screen.getch()
        if key in (ord("q"), 3):
            return None
        if key == ord("r"):
            due = 0
        offset += {
            curses.KEY_DOWN: 1,
            curses.KEY_UP: -1,
            curses.KEY_NPAGE: page,
            curses.KEY_PPAGE: -page,
            curses.KEY_HOME: -len(lines),
            curses.KEY_END: len(lines),
        }.get(key, 0)


def watch(parser, read, interval, stop=()):
    parser.add_argument(
        "--once", action="store_true", help="Print one snapshot and exit"
    )
    parser.add_argument(
        "--interval", type=int, default=interval, help="Seconds between refreshes"
    )
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be positive")
    live = (
        not args.once
        and sys.stdout.isatty()
        and sys.stdin.isatty()
        and os.environ.get("TERM") not in (None, "dumb")
    )
    try:
        while True:
            if live:
                view = curses.wrapper(
                    dashboard, lambda: read(args), args.interval, stop
                )
                if view is None:
                    return
            else:
                view = read(args)
            for row in view.layout(112):
                print("".join(text for text, _ in row))
            if args.once or view.state in stop:
                return
            print(flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass
    except (OSError, sqlite3.Error, json.JSONDecodeError, KeyError) as exc:
        sys.exit(f"Cannot read progress: {exc}")
