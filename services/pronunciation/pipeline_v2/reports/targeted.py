"""Verify 4H request coverage against the previous review packets."""

import csv
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from ..stage4g import verify
from ..targeted import RULES


def check(folder):
    verify(folder)
    meta = json.loads((folder / "summary.json").read_text())
    before = (
        folder.parents[1] / "stage4g" / meta["parent"] / "reports/review-packets.csv"
    )
    with before.open(encoding="utf-8-sig") as f:
        tasks = [r for r in csv.DictReader(f) if r["task"] != "Rehearse whole take"]
    wanted = {(r["language"], l) for r in tasks for l in r["locations"].splitlines()}
    if wanted != {(rule["lang"], rule["location"]) for rule in RULES}:
        raise ValueError("Packet drift")
    db = sqlite3.connect((folder / "ledger.db").as_uri() + "?mode=ro", uri=True)
    found = []
    for lang in meta["profiles"]:
        for line in (folder / lang / "catalog/plan.jsonl").open():
            r = json.loads(line)
            loc = r["location"]
            if (lang, loc) not in wanted:
                continue
            wanted.remove((lang, loc))
            units = [("word", w) for w in r["words"]] + [
                ("passage", p)
                for u in r["narration"]
                for p in u.get("reviewed_clauses", [u])
            ]
            expected = Counter(
                (kind, *u["span"], v, u["spoken"])
                for kind, u in units
                for v in meta["profiles"][lang]
            )
            actual = Counter(
                db.execute(
                    "select kind,lo,hi,voice,prompt from occurrence join request on request.id=occurrence.request where location=? and lang=?",
                    (loc, lang),
                )
            )
            if actual != expected or not expected or r["holds"]:
                raise ValueError(loc)
            found.append(
                {
                    "language": lang,
                    "location": loc,
                    "text": r["text"],
                    "spoken": " | ".join(
                        u["spoken"] for kind, u in units if kind == "passage"
                    ),
                }
            )
    if wanted:
        raise ValueError(wanted)
    db.close()
    out = folder / "reports"
    out.mkdir(exist_ok=True)
    with (out / "resolved.csv").open("w") as f:
        w = csv.DictWriter(f, fieldnames=found[0].keys())
        w.writeheader()
        w.writerows(found)
    print(len(tasks), len(found))


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
