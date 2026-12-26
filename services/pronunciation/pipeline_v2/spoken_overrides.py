"""Reviewed spoken text for letters and numerals, applied by location.

readings.csv changes only what the voice receives. Reader text and spans stay.
"""

import csv
from difflib import SequenceMatcher
from functools import cache
from pathlib import Path

PATH = Path(__file__).with_name("readings.csv")


@cache
def table():
    with PATH.open(newline="") as f:
        rows = list(csv.DictReader(f))
    found = {(r["lang"], r["location"], r["kind"], r["written"]): r for r in rows}
    if len(found) != len(rows):
        raise ValueError("Duplicate reading row")
    return found


def replaced(unit, row):
    # A retry must not fall back to the old reading.
    return unit | {"spoken": row["reading"], "alternate": None}


def spread(parts, row):
    """Make the row's edits inside whichever clip holds each one."""
    edits = [
        op for op in SequenceMatcher(None, row["queued"], row["reading"], False).get_opcodes()
        if op[0] != "equal"
    ]
    out, start, done = [], 0, 0
    for part in parts:
        text = part["spoken"]
        end = start + len(text)
        here = [op for op in edits if start <= op[1] and op[2] <= end]
        done += len(here)
        for _, a, b, c, d in reversed(here):
            text = text[: a - start] + row["reading"][c:d] + text[b - start :]
        out.append(replaced(part, {"reading": text}) if here else part)
        start = end + 1
    if done != len(edits):
        raise ValueError("Reading crosses two clips")
    return out


def apply(lang, location, text, parts, words, used, rows=None):
    """Return the sentence parts and words to request, recording rows applied."""
    rows = table() if rows is None else rows
    key = (lang, location, "sentence", "")
    row = rows.get(key)
    if row:
        if " ".join(p["spoken"] for p in parts) != row["queued"]:
            raise ValueError("Reading no longer matches " + location)
        parts = [replaced(parts[0], row)] if len(parts) == 1 else spread(parts, row)
        used.add(key)
    out = []
    for w in words:
        key = (lang, location, "word", text[slice(*w["span"])])
        row = rows.get(key)
        if row and not w["holds"] and w["spoken"]:
            if w["spoken"] != row["queued"]:
                raise ValueError("Reading no longer matches " + location)
            w = replaced(w, row)
            used.add(key)
        out.append(w)
    return parts, out
