"""Confirm the targeted decisions through the reader's actual candidate lookup."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from babeling_nlp.define import lookup_candidates


def check(root, out):
    results = []
    with closing(
        sqlite3.connect(
            (root / "definitions.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        for row in map(json.loads, (out / "decisions.jsonl").read_text().splitlines()):
            if not row.get("targeted"):
                continue
            candidates = lookup_candidates(
                db.cursor(), row["spelling"], row["lang"], 10
            )
            matches = [
                s
                for c in candidates
                if c["gloss_lang"] == row["gloss_lang"]
                and c["pos"] == row["pos"]
                and c["lemma"] == row["spelling"]
                for s in c["senses"]
            ]
            sid = f"{row['gloss_lang']}:{row['source_id']}:{row['ordinal']}"
            selected = [s["gloss"] for s in matches if s["id"] == sid]
            assert selected == (
                [row["replacement"]] if row["action"] == "replace" else []
            ), row["spelling"]
            assert all(row["gloss"] != s["gloss"] for s in matches)
            assert all(
                token not in (row["replacement"] or "")
                for token in (
                    "http",
                    "à vérifier",
                    "[Alt:",
                    "([1])",
                    "\n#",
                    "Template:",
                )
            )
            results.append(
                dict(
                    word=row["spelling"],
                    id=sid,
                    action=row["action"],
                    remaining=[s["gloss"] for s in matches],
                )
            )
    assert len(results) == 22
    known = {x["word"]: x["remaining"] for x in results}
    assert all(
        known[w]
        for w in ("vorzugsweise", "ausnahmsweise", "zwangsweise", "poulée", "écaler")
    )
    assert len(known["opened-toe"]) == len(known["closed-toe"]) == 2
    (out / "targeted.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2)
    )
    print([r["word"] for r in results if not r["remaining"]])


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
