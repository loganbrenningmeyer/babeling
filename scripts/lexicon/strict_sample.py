"""Sample strict review decisions for a manual check. Read-only on the run."""

import argparse
import csv
import json
import random
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from . import enrich as e


def sample(source, output, approved=10, held=5, seed=0):
    groups = defaultdict(list)
    with closing(e.readonly(source)) as db:
        db.execute("BEGIN")
        for uid, lang, target, verdict in db.execute("""
                SELECT s.id,s.lang,a.target,a.code FROM audit a JOIN seed s ON s.id=a.id
                WHERE a.stage='strict' ORDER BY s.id,a.target"""):
            groups[lang + target, verdict == "OK"].append((uid, target))
        if not groups:
            raise ValueError("No strict reviews imported yet")
        pick = random.Random(seed)
        with output.open("w", newline="", encoding="utf-8-sig") as handle:
            out = csv.writer(handle)
            out.writerow("direction strict word pos source_definition draft reviewer_meaning your_verdict notes".split())
            for (pair, ok), keys in sorted(groups.items()):
                for uid, target in pick.sample(keys, min(approved if ok else held, len(keys))):
                    word, pos, sense, gloss, detail = db.execute("""
                        SELECT s.spelling,s.pos,s.gloss,d.gloss,a.detail FROM draft d
                        JOIN seed s USING(id) JOIN audit a ON a.id=+d.id AND a.target=+d.target
                        AND a.stage='strict' WHERE d.id=? AND d.target=?""", (uid, target)).fetchone()
                    value = json.loads(detail)
                    out.writerow([pair, value["verdict"], word, pos, sense, gloss, value["meaning"], "", ""])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("work/enrichment/level75/run.sqlite"))
    p.add_argument("--output", type=Path, default=Path("outputs/enrichment-level75/strict-sample.csv"))
    a = p.parse_args()
    sample(a.source, a.output)
    print("Wrote", a.output)


if __name__ == "__main__":
    main()
