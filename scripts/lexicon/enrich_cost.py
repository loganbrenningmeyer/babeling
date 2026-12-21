"""Offline price scenarios. No network requests to Luna or Modal."""
import argparse
from collections import Counter
from contextlib import closing
import json
import random
from pathlib import Path

import tiktoken

from .enrich import LANGS, SIZE, SCOPES, compact, readonly, request


def estimate(db, scope):
    enc = tiktoken.get_encoding("o200k_base")
    count = lambda s: len(enc.encode_ordinary(compact(s)))
    costs = []
    for lang in LANGS:
        totals = Counter()
        rng = random.Random(lang)
        sample = []
        seen = 0
        for targets, *row in db.execute(
            f"SELECT targets,spelling,pos,ref,gloss,example FROM seed AS s NOT INDEXED "
            f"WHERE lang=? AND {SCOPES[scope]}", (lang,)
        ):
            for target in targets.split():
                totals[target] += 1
                seen += 1
                if seen <= 3200:
                    sample.append(row)
                else:
                    j = rng.randrange(seen)
                    if j < 3200:
                        sample[j] = row
        if not sample:
            continue
        inputs = outputs = 0
        for start in range(0, len(sample), SIZE):
            group = sample[start:start+SIZE]
            inputs += count(request(lang, "fr", group, False))
            inputs += count(request(lang, "fr", [r+[""] for r in group], True))
            outputs += sum(count({str(i): value for i in range(len(group))}) for value in ("", True))
        n = totals.total()
        record = dict(language=lang, slots=n, targets=dict(totals), sample=len(sample))
        for length in (8, 16, 32):
            inp = round(n*(inputs/len(sample)+length))
            out = round(n*(outputs/len(sample)+length))
            record[str(length)] = dict(input=inp, output=out, batch=(inp*.05+out*.25)/1e6)
        costs.append(record)
    return costs


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scopes", choices=SCOPES, nargs="+", default=["pud","catalog","focused","combined"])
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with closing(readonly(args.plan)) as db:
        report = {k: estimate(db, k) for k in args.scopes}
    (args.output / "costs.json").write_text(json.dumps(report, indent=2))
    for k, rows in report.items():
        print(k, [(r["language"], r["slots"], round(r["16"]["batch"],3)) for r in rows])
        print(sum(r["slots"] for r in rows), [sum(r[x]["batch"] for r in rows) for x in ("8","16","32")])
