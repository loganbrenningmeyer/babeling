#!/usr/bin/env python3
"""No credentials or network calls. Use python3 watch.py --once for a snapshot."""

import argparse
import sqlite3
import sys
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from prepare import default, root

sys.path.insert(0, str(root / "scripts"))
from watch_ui import View, elapsed, tone, watch


def duration(seconds):
    m = round(seconds / 60)
    return f"{m // 1440}d {m // 60 % 24:02}h {m % 60:02}m"


def snapshot(args):
    path = (args.folder / "queue.db").resolve()
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=15)
    ) as db:
        db.execute("begin")
        return queue_view(db, args.folder, args.detail)


def queue_view(db, folder, detail):
    totals = db.execute("""select count(*),sum(state='accepted'),sum(state='leased'),sum(state='quarantine'),
 sum(attempt),coalesce(sum(bytes),0),coalesce(sum(seconds),0),
 coalesce(sum(case when kind='passage' and state in ('pending','leased') then size else 0 end),0),
 sum(kind='word' and state in ('pending','leased')) from jobs where state!='excluded'""").fetchone()
    n, ok, busy, failed, retries, size, seconds, chars, words = (v or 0 for v in totals)
    archived = db.execute(
        "select 1 from sqlite_master where type='table' and name='prior_letter_attempts'"
    ).fetchone()
    if archived:
        retries += db.execute("select sum(attempt) from prior_letter_attempts").fetchone()[0]
    now = time.time()
    groups, hourly = db.execute(
        "select count(*),coalesce(sum(rate),0) from charges where stop is null"
    ).fetchone()
    title = "RUNNING" if groups else "STAGED"
    if not n:
        title = "EMPTY"
    elif ok == n:
        title = "VERIFIED RECEIPTS"
    elif ok + failed == n:
        title = "REVIEW REQUIRED"
    elif (folder / "STOP").exists():
        title = "DRAINING" if groups else "PAUSED"

    view = View(f"Pronunciation  /  {folder.name}", title)
    view.progress("Accepted", ok, n, "good")
    view.metrics(
        f"{n - ok - failed - busy:,} pending",
        f"{busy:,} leased",
        (f"{failed:,} quarantined", "bad" if failed else ""),
        (
            f"{retries:,} failed attempt{'s' if retries != 1 else ''}",
            "warn" if retries else "",
        ),
    )
    if archived:
        total, passed, quarantined = db.execute(
            "select count(*),sum(state='accepted'),sum(state='quarantine') "
            "from jobs where id in (select id from prior_letter_attempts)"
        ).fetchone()
        view.line(
            f"Requeued letters  {passed}/{total} accepted  ·  {quarantined} quarantined"
            "  ·  Failed attempts include previous runs", "dim"
        )
    view.metrics(
        f"{duration(seconds)} audio",
        f"{size / 2**30:.2f} GiB FLAC",
        f"{chars:,} chars + {words:,} words left",
    )

    workers = db.execute(
        "select id,stage,passrate,wordrate,seen from workers order by stage, started desc"
    ).fetchall()
    current = [row for row in workers if row[1] != "retired"]
    retired = [row for row in workers if row[1] == "retired"]
    active = [row for row in current if row[1] == "active" and row[4] > now - 720]
    p = sum(row[2] or 0 for row in active)
    w = sum(row[3] or 0 for row in active)
    cost = db.execute(
        "select coalesce(sum(rate*(coalesce(stop,?)-start)/3600),0) from charges",
        (now,),
    ).fetchone()[0]
    view.section("GPU cost  /  upper estimate")
    view.metrics(
        (f"${cost:.3f} elapsed", "bold"), f"${hourly:.2f}/h", f"{groups} open groups"
    )
    cap = db.execute("select value from meta where key='budget'").fetchone()
    budget = float(cap[0]) if cap else None
    if budget is not None:
        balance = budget - cost
        view.metrics(
            f"${budget:.2f} budget",
            (
                f"${abs(balance):.2f} "
                + ("remaining" if balance >= 0 else "over budget"),
                "bad" if balance < 0 else "",
            ),
        )
    if (chars or words) and (p or not chars) and (w or not words):
        eta = ((chars / p if chars else 0) + (words / w if words else 0)) * 1.15
        projected = cost + eta * hourly / 3600
        view.metrics(
            (f"ETA {duration(eta)}", "bold"),
            (
                f"${projected:.2f} projected",
                "warn" if budget is not None and projected > budget else "",
            ),
            "Active probes + 15% overhead",
        )
    elif chars or words:
        view.line("ETA pending fresh active probe rates.", "dim")

    view.section(f"Workers  /  {len(current)} current  ·  {len(retired)} retired")
    if current:
        view.counts(Counter(row[1] for row in current))
    if active:
        view.line(f"Active probes  {p:,.1f} chars/s  ·  {w:,.2f} words/s")
    if current:
        worker_table(view, current, now)
    if detail:
        for axis, label, table in [
            ("lang", "Language", "units u join jobs j on u.id=j.unit"),
            ("book", "Book", "titles t join jobs j on t.unit=j.unit"),
        ]:
            view.section(f"Progress by {label.lower()}")
            if axis == "book":
                view.line(
                    "Shared clips count for each linked book. Overall counts are unique.",
                    "dim",
                )
            view.table_header(
                f"{label:35} {'Accepted / total':>19}    {'Done':>7}   Flagged"
            )
            for name, accepted, total, bad in db.execute(
                f"select {axis},sum(state='accepted'),count(*),sum(state='quarantine') from {table} where state!='excluded' group by 1 order by 1"
            ):
                style = "good" if accepted == total else "live"
                flag = "bad" if bad else "dim"
                view.table_row(
                    [
                        (f"{name:35} {accepted:8,} / {total:8,}", ""),
                        (f"    {accepted / total:7.2%}", style),
                        (f"   {bad:7,}", flag),
                    ],
                    [
                        (name, "bold"),
                        (f"  {accepted / total:.2%}", style),
                        (f"  {accepted:,}/{total:,} accepted", ""),
                        (f"  {bad:,} flagged", flag),
                    ],
                )
    if retired:
        view.section(f"Retired workers  /  latest {min(50, len(retired))}")
        worker_table(view, retired[:50], now)
    return view


def worker_table(view, workers, now):
    view.table_header(
        f"{'Worker':25}   {'Stage':13}   {'chars/s':>8}   {'words/s':>8}   Last seen"
    )
    for name, stage, chars, words, seen in workers:
        stale = stage == "active" and now - seen >= 720
        status = "active stale" if stale else stage
        style = "warn" if stale else tone(stage)
        last = elapsed(now - seen)
        view.table_row(
            [
                (f"{name:25}   ", ""),
                (f"{status:13}", style),
                (f"   {chars or 0:8.1f}   {words or 0:8.2f}   {last}", ""),
            ],
            [
                (name, ""),
                (f"  {status}", style),
                (f"  {last} ago", "dim"),
                (f"  {chars or 0:.1f} chars/s", ""),
                (f"  {words or 0:.2f} words/s", ""),
            ],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=default)
    parser.add_argument(
        "--detail", action="store_true", help="Include language and book progress"
    )
    watch(parser, snapshot, 10)
