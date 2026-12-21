"""Prepare the frozen 75% run. This module never submits paid work."""

import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path
from . import enrich_run as run

ROOT = Path("work/enrichment/level75")
BASE = Path("work/japanese-reader/definitions.sqlite")


def prepare():
    with open("outputs/enrichment-level/directions.csv") as f:
        selected = [r for r in csv.DictReader(f) if float(r["current_pct"]) < 75]
    expected = {r["pair"]: int(r["slots"]) for r in selected}
    if len(expected) != 32 or sum(expected.values()) != 807940:
        raise ValueError("Scope changed")
    run.prepare(ROOT, Path("work/enrichment/eight.sqlite"), BASE)
    (ROOT / "selection.json").write_text(json.dumps(selected, indent=2))
    with sqlite3.connect(ROOT / "run.sqlite") as db:

        def subset(l, ts):
            return " ".join(t for t in ts.split() if l + t in expected)

        db.create_function("subset", 2, subset)
        db.execute("UPDATE seed SET targets=subset(lang,targets)")
        db.execute("DELETE FROM seed WHERE targets=''")
        counts = Counter(
            l + t
            for l, ts in db.execute("SELECT lang,targets FROM seed")
            for t in ts.split()
        )
        if counts != expected:
            raise ValueError("Incorrect coverage filter")
        db.execute("UPDATE run_config SET expected=?", (counts.total(),))
        db.commit()
        run.export(db, ROOT / "draft", "draft")
        seen = set()
        counts.clear()
        for path in sorted((ROOT / "draft").glob("*/map.jsonl")):
            with path.open() as idx, (path.parent / "requests.jsonl").open() as stream:
                for line, body in zip(idx, stream, strict=True):
                    key, l, t, stage, ids = json.loads(line)
                    req = json.loads(body)
                    if (
                        stage
                        or key in seen
                        or key != req["custom_id"]
                        or req["body"]["model"] != "gpt-6-luna"
                        or len(ids) != len(json.loads(req["body"]["input"]))
                    ):
                        raise ValueError("Bad draft request")
                    seen.add(key)
                    counts[l + t] += len(ids)
        if counts != expected:
            raise ValueError("Incorrect batch totals")
        (ROOT / "verified").write_text(str(counts.total()))
        print(len(counts), counts.total(), sum(float(r["batch_usd"]) for r in selected))


if __name__ == "__main__":
    prepare()
