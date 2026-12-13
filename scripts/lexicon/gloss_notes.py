"""Collect inline maintenance markers and orphan examples following dated citations."""

import json
import re
import sqlite3
import sys
from pathlib import Path

from .audit_glosses import flag


def scan(db, stream):
    for a, w, p, e, u, raw in db.execute(
        "select lang,lemma,pos,gloss_lang,source_id,senses_json from dict_entries"
    ):
        previous = False
        for s in json.loads(raw):
            g = s["gloss"]
            reasons = []
            if previous:
                reasons.append("following")
            if (
                "^([" in g
                or " — (" in g
                or "→ISBN" in g
                or "— (" in g
                or "→OCLC" in g
                or "→DOI" in g
            ):
                reasons.append("notes")
            previous = e == "en" and (
                flag(g)[0] == "citation at start"
                or re.match(
                    r"^\d{4} (?:January|February|March|April|May|June|July|August|September|October|November|December)\b",
                    g,
                )
            )
            if reasons:
                print(
                    json.dumps(
                        [a, w, p, e, u, s["ordinal"], g, reasons], ensure_ascii=False
                    ),
                    file=stream,
                )


if __name__ == "__main__":
    with open(sys.argv[2], "w") as f:
        scan(
            sqlite3.connect(
                Path(sys.argv[1]).resolve().as_uri() + "?mode=ro", uri=True
            ),
            f,
        )
