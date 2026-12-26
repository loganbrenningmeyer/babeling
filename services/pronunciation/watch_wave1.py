#!/usr/bin/env python3
"""Wave 1 or consolidated receipts. GPU charges and budget cover the entire sentence queue."""

import argparse
import fcntl
import json
import sqlite3
from contextlib import closing

from prepare import default, root
from watch import queue_view, watch


def controller_active(folder):
    # The controller holds an exclusive lock for its full lifetime.
    try:
        with (folder / "controller.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except FileNotFoundError:
        return False
    return False


def snapshot(args):
    folder = default.parent / "audio-sentence-24"
    base = root / "work/split-reconciliation"
    with closing(sqlite3.connect((folder / "queue.db").resolve().as_uri() + "?mode=ro")) as db:
        db.execute("begin")
        selection = db.execute("select value from meta where key='selection'").fetchone()
        for label, path in [("Combined", "combined/campaign"), ("Wave 1", "second/wave1")]:
            file = base / path / "receipt.json"
            if file.exists():
                receipt = json.loads(file.read_text())
                if selection == (receipt["selection"],):
                    break
        else:
            raise SystemExit("The active queue matches no campaign receipt.")
        db.execute("""create temp view jobs as select j.* from main.jobs j
                      join main.sentences s on s.job=j.id where s.selected=1""")
        if db.execute("select count(*) from jobs").fetchone()[0] != receipt["pending"]:
            raise SystemExit("Campaign job count mismatch.")
        view = queue_view(db, folder, args.detail)
        view.header[1] = (f"  {label}  /  cumulative fleet costs", "bold")
        if db.execute("select 1 from charges where stop is null").fetchone() and not controller_active(folder):
            view.state = "CONTROLLER OFFLINE"
            view.header[0] = (view.state, "bad")
            view.rows.insert(0, [("Worker states are stale. Check Salad for billable groups.", "bad")])
        return view


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detail", action="store_true", help="Include language and book totals")
    watch(parser, snapshot, 5)
