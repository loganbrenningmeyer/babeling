#!/usr/bin/env python3
"""No credentials or network calls. Use python3 watch.py --once for a snapshot."""

import argparse
import json
import sqlite3
import sys
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from wait_cost import credit
from downloads import FRESH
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
 sum(kind='word' and state in ('pending','leased')),sum(state='held') from jobs where state!='excluded'""").fetchone()
    n, ok, busy, failed, retries, size, seconds, chars, words, held = (v or 0 for v in totals)
    archived = db.execute(
        "select 1 from sqlite_master where type='table' and name='prior_letter_attempts'"
    ).fetchone()
    if archived:
        retries += db.execute("select sum(attempt) from prior_letter_attempts").fetchone()[0]
    recovery = db.execute(
        "select 1 from sqlite_master where type='table' and name='spanish_passage_recovery'"
    ).fetchone()
    if recovery:
        retries += db.execute("select coalesce(sum(attempt),0) from spanish_passage_recovery").fetchone()[0]
    now = time.time()
    groups, hourly = db.execute(
        "select count(*),coalesce(sum(rate),0) from charges where stop is null"
    ).fetchone()
    title = "RUNNING" if groups else "STAGED"
    if not n:
        title = "EMPTY"
    elif ok == n:
        title = "VERIFIED RECEIPTS"
    elif ok + failed + held == n:
        title = "REVIEW REQUIRED"
    elif (folder / "STOP").exists():
        title = "DRAINING" if groups else "PAUSED"

    label = folder.name
    meta = dict(db.execute("select key,value from meta where key in ('engine','lang')"))
    if meta.get("engine") == "qwen-expansion-v1":
        language = {"ko": "Korean", "pt": "Brazilian Portuguese", "ja": "Japanese"}[meta["lang"]]
        label = f"{language}  /  {label}"
    elif meta.get("engine") == "silma-v1":
        label = f"Arabic  /  {label}"
    view = View(f"Pronunciation  /  {label}", title)
    view.progress("Accepted", ok, n, "good")
    view.metrics(
        f"{n - ok - failed - busy - held:,} pending",
        f"{busy:,} leased",
        (f"{failed:,} quarantined", "bad" if failed else ""),
        (
            f"{retries:,} failed attempt{'s' if retries != 1 else ''}",
            "warn" if retries else "",
        ),
    )
    if recovery:
        for prior, count, done, flagged in db.execute(
            """select r.state,count(*),sum(j.state='accepted'),sum(j.state='quarantine')
               from spanish_passage_recovery r join jobs j on j.id=r.id group by r.state"""
        ):
            label = "repairs" if prior == "quarantine" else "resumed"
            view.line(f"Spanish male {label}  {done:,}/{count:,} accepted  ·  {flagged:,} quarantined", "dim")
    if held:
        for voice, count in db.execute(
            "select voice,count(*) from jobs where state='held' group by voice"
        ):
            view.line(f"Paused  {voice}  ·  {count:,} held  ·  excluded from ETA", "warn")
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
    # A missing heartbeat is a warning, not proof of a dead lease.
    current = [
        (name, "quiet" if stage == "active" and now - seen >= 180 else stage, p, w, seen)
        for name, stage, p, w, seen in workers if stage != "retired"
    ]
    retired = [row for row in workers if row[1] == "retired"]
    active = [row for row in current if row[1] == "active" and row[4] > now - 720]
    p = sum(row[2] or 0 for row in active)
    w = sum(row[3] or 0 for row in active)
    cost = db.execute(
        "select coalesce(sum(rate*(coalesce(stop,?)-start)/3600),0) from charges",
        (now,),
    ).fetchone()[0]
    tier = db.execute("select value from meta where key='priority'").fetchone()
    label = f"  ·  {tier[0]} priority" if tier else ""
    view.section("GPU usage  /  lifecycle estimate" + label)
    try:
        bill = json.loads((folder / "billing.json").read_text())
        age = now - bill["asof"]
        view.line(
            f"${bill['cost']:.3f} estimated  ·  {bill['paid']/3600:.2f} running GPU-h"
            f"  ·  {bill['wait']/3600:.2f} waiting GPU-h  ·  {elapsed(age)} ago",
            "warn" if age > 300 else "dim",
        )
    except (OSError, ValueError, KeyError, TypeError):
        view.line("Lifecycle estimate unavailable", "dim")
    excluded=credit(db,now)
    cost-=excluded
    view.section("Controller budget  /  conservative estimate")
    if excluded:
        view.line(f"${excluded:.2f} confirmed download time excluded · uncertain time included","dim")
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
    status = db.execute("select value from meta where key='adaptive'").fetchone()
    scaling = json.loads(status[0]) if status and groups else None
    if scaling and now - scaling["asof"] > 120:
        view.line("Adaptive controller status stale · check receiver", "warn")
        scaling = None
    if scaling:
        a = scaling
        view.metrics(
            f"${a['reserve']:.2f} reserved",
            f"${a['free']:.2f} unreserved",
            f"{a['launches']} launch attempts left" if a["launches"] is not None else f"Cooldown protection · {a['group_limit']} group cap",
        )
        view.section(
            f"Adaptive  /  {len(active)} productive  ·  {a['target']} target  ·  {a['limit']} ceiling"
        )
        view.metrics(
            a["reason"], f"{a['starting']}/{a.get('start_limit',8)} starting", f"{a['due']} near expiry"
        )
        view.metrics(
            f"{elapsed(a['steady'])} steady",
            f"{a['delay']:.2f}s max receiver time",
            f"{a['rejected']} rejected in {elapsed(a['seconds'])}",
        )
        if a.get("provisional") is not None:
            view.line(f"Sentence qualification · {a['provisional']} provisional · 65 chars/s with vacancies · speed misses excluded from cooldown", "dim")
        if a["seconds"] >= 60 and a["speed"] > 0:
            view.metrics(
                f"{a['speed']:,.1f} accepted chars/s over {elapsed(a['seconds'])}",
                f"{a['efficiency']:,.0f} chars/$ since stage start (upper spend)",
            )
            eta = chars / a["speed"]
            projected = cost + eta * hourly / 3600
            if len(active) != a["target"] or groups != a["target"]:
                view.line(
                    "ETA pending steady capacity · recent throughput includes deployment gaps.",
                    "dim",
                )
            elif budget is not None and projected > budget:
                view.metrics(
                    f"Recent pace {duration(eta)}",
                    ("May pause at budget before completion", "warn"),
                )
            else:
                view.metrics(
                    f"Recent pace {duration(eta)}",
                    f"${projected:.2f} projected at current group count",
                )
            if budget and budget > cost and hourly:
                needed = chars * hourly / (3600 * (budget - cost))
                view.line(
                    f"To finish within budget at {groups} open groups · {needed:,.1f} accepted chars/s needed",
                    "dim",
                )
        else:
            view.line("Collecting accepted uploads for measured ETA…", "dim")
        launches = {n for n, stage, *_ in current if stage == "launch"}
        pulls = {n: data for n, data in a.get("pulls", {}).items() if n in launches}
        if pulls:
            view.section("Image downloads  /  Salad")
            for name, info in sorted(pulls.items()):
                age = now - info["at"]
                if age > FRESH:
                    view.line(
                        f"{name}  ·  last report {elapsed(age)} ago  ·  stale", "warn"
                    )
                    continue
                state = info["state"]
                detail = (
                    "slow"
                    if info["slow"]
                    else "near completion"
                    if info["progress"] >= 0.8
                    else f"no 1% gain for {elapsed(info['idle'])}"
                    if info["idle"] >= 90
                    else "monitoring"
                )
                view.metrics(
                    name,
                    f"{info['progress']:.1%} {state}",
                    (detail, "warn" if info["slow"] else "dim"),
                    f"updated {elapsed(age)} ago",
                )
            if a.get("spares"):
                view.line(
                    f"Extra candidate allowance  {a['spares']}  ·  productive target unchanged",
                    "dim",
                )
    elif (chars or words) and (p or not chars) and (w or not words):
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
        if any(row[1] == "quiet" for row in current):
            view.line(
                "Quiet workers have not checked in for 3+ min and are excluded from ETA.",
                "warn",
            )
    if active:
        view.line(f"Active probes  {p:,.1f} chars/s  ·  {w:,.2f} words/s")
    if current:
        if scaling:
            current = [
                (
                    n,
                    f"pull {info['progress']:.1%}"
                    if stage == "launch"
                    and (info := scaling.get("pulls", {}).get(n))
                    and info["state"] == "downloading"
                    and now - info["at"] <= FRESH
                    else stage,
                    p,
                    w,
                    t,
                )
                for n, stage, p, w, t in current
            ]
        worker_table(view, current, now, scaling["scores"] if scaling else None)
    if detail:
        books = "titles t join jobs j on t.unit=j.unit"
        if db.execute("select 1 from meta where key='scope' and value='sentence-v1'").fetchone():
            books = """(select distinct s.job, json_extract(o.value,'$.location[0]') book
                from sentences s, json_each(s.record,'$.occurrences') o) t
                join jobs j on t.job=j.id"""
        for axis, label, table in [
            ("lang", "Language", "units u join jobs j on u.id=j.unit"),
            ("book", "Book", books),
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


def worker_table(view, workers, now, scores=None):
    second = "net c/s" if scores is not None else "words/s"
    view.table_header(
        f"{'Worker':25}   {'Stage':13}   {'chars/s':>8}   {second:>8}   Last seen"
    )
    for name, stage, chars, words, seen in workers:
        measured = scores.get(name) if scores is not None else words
        value = f"{measured:.2f}" if measured is not None else "—"
        status = stage
        style = "warn" if stage == "quiet" else tone(stage)
        last = elapsed(now - seen)
        view.table_row(
            [
                (f"{name:25}   ", ""),
                (f"{status:13}", style),
                (f"   {chars or 0:8.1f}   {value:>8}   {last}", ""),
            ],
            [
                (name, ""),
                (f"  {status}", style),
                (f"  {last} ago", "dim"),
                (f"  {chars or 0:.1f} chars/s", ""),
                (f"  {value} {second}", ""),
            ],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=default)
    parser.add_argument(
        "--detail", action="store_true", help="Include language and book progress"
    )
    watch(parser, snapshot, 10)
