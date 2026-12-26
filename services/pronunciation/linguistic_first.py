"""Replay the A.5.1 linguistic review using frozen evidence. No API or queue writes."""

import argparse
import csv
import json
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from reconcile_first import encode
from repair_first import PINS, RUN, WORD, default, digest, location, require


def decide(r, v, note):
    reason = r["reason"]
    if note:
        return note
    if reason in ("protect_edited_word", "title_name"):
        return "C", "Protect verified word or scoped name"
    if reason == "heading":
        return "U", "Review entire heading before moving a line break"
    if reason in ("terminal_brace", "editorial_braces"):
        return "S", "Verify punctuation against edition and adjacent paragraphs"
    if reason == "spanish_timing":
        return "A", "Corrected spoken input needs alignment verification"
    if reason in ("revisit_cut", "protect_name", "prior_merge"):
        return "D", "Recompute from final boundaries and receipt state"
    left, right = r["context"].split(" | ", 1)
    votes = [v[key][-1] for key in ["o", "g", "ref"] if key in v]
    focus = v.get("focus", "")[-1:]
    if reason in ("terminal_capital", "short_stop"):
        # Exclamations repeated verbatim can form one rhythmic refrain.
        a, b = WORD.findall(left.casefold()), WORD.findall(right.casefold())
        if any(a[-n:] == b[:n] for n in range(1, min(len(a), len(b), 4) + 1)):
            return "U", "Repeated expression"
        if focus in ("C", "U"):
            return "U", "Isolated review questions terminal stop"
        if votes.count("B") >= 2 or (focus == "B" and "B" in votes):
            return "B", "Terminal punctuation with corroborated restart"
    if reason in (
        "french_attribution",
        "quotation_end",
        "introduced_speech",
        "quoted_or_layout_clause",
    ):
        if reason == "quoted_or_layout_clause" and not re.search(
            r'[!?][“”»’"«]+,\s*$', left
        ):
            return "U", "Check quote ownership and attribution"
        if votes.count("B") >= 2 and focus not in ("C", "U"):
            return "B", "Speech or quotation boundary with corroboration"
    if reason in ("ellipsis", "lowercase_clause", "unpunctuated"):
        if reason == "unpunctuated" and (
            left.strip().isupper()
            or right.strip().isupper()
            or right.strip().startswith(("—", "«", "„", "“"))
        ):
            return "U", "Possible heading, interrupted speech or quotation"
        if votes.count("C") >= 2 and focus not in ("B", "U"):
            return "C", "Continuation supported by at least two readings"
    if (
        reason == "other_clause"
        and r["issue"] == "sentence_comma + other"
        and votes.count("C") >= 2
        and focus not in ("B", "U")
    ):
        return "C", "Internal comma with corroboration"
    return "U", "No safe rule or conflicting evidence"


def build(base, out):
    src = base / "phase-a5-1"
    run = json.loads((src / "run.json").read_text())
    for n, h in run["hashes"].items():
        require(digest((src / n).read_bytes()) == h, n)
    frozen = base / "split-audit/verified.jsonl"
    require(
        digest(frozen.read_bytes()) == PINS["split-audit/verified.jsonl"],
        "Wrong edition",
    )
    a5 = base / "phase-a5"
    require(json.loads((a5 / "manifest.json").read_text())["run"] == RUN, "Wrong run")

    def readcsv(n):
        with (a5 / n).open() as f:
            return {int(r["finding"]): r for r in csv.DictReader(f)}

    rows = readcsv("routes.csv")
    sample = readcsv("sample.csv")
    evidence = {}
    for tag, v in json.loads((src / "votes.json").read_text()).items():
        require(int(tag) == min(v["findings"]), "Invalid marker")
        for fid in v["findings"]:
            require(
                fid not in evidence
                and location(rows[fid]) == location(rows[int(tag)])
                and rows[fid]["char_offset"] == rows[int(tag)]["char_offset"],
                "Wrong mapping",
            )
            evidence[fid] = v
    notes = {}
    for s in (src / "editorial.tsv").read_text().splitlines():
        code, ids, reason = s.split("|")
        for i in map(int, ids.split()):
            require(
                i in rows and i not in notes and code in ("B", "C", "L", "K", "U"),
                "Unrecognized note",
            )
            notes[i] = (code, reason)
    result = {}
    groups = defaultdict(list)
    decisions = Counter()
    for i, r in rows.items():
        v = evidence.get(i, {})
        code, why = decide(r, v, notes.get(i))
        existing = r["issue"] != "possible_merged_slot"
        action = {
            "C": "join" if existing else "keep_together",
            "B": "keep_boundary" if existing else "split",
            "K": "preserve_layout",
            "L": "link_prose",
            "D": "dependent",
            "S": "source_check",
            "A": "timing",
            "U": "hold",
        }[code]
        rec = {
            "finding": i,
            "next": action,
            "basis": why,
            "sample": int(i in sample),
            "editorial_note": int(i in notes),
            "codes": "".join(v.get(k, "-")[-1] for k in ["o", "g", "ref", "focus"]),
            **{k: x for k, x in r.items() if k != "finding"},
        }
        groups[location(r)].append(rec)
        result[i] = rec
        decisions[action] += 1
    require(len(result) == 4237 and len(groups) == 2864, "Incomplete audit")
    blocks = defaultdict(set)
    before = {}
    with (a5 / "proposals.jsonl").open() as f:
        for p in map(json.loads, f):
            loc = tuple(p["location"])
            if "receipt_exception" in p["risks"]:
                blocks[loc].add("receipt_exception")
            if p["before"]:
                before[loc] = tuple(p["before"]["location"])
            for r in groups[loc]:
                if r["next"] in ("source_check", "link_prose", "hold", "timing"):
                    blocks[loc].add(r["next"])
                    if loc in before and r["reason"] in ("layout", "restore_prose"):
                        blocks[before[loc]].add("adjacent_source")
    actual = Counter()
    checks = Counter()
    with (out / "edges.jsonl").open("w") as dest, frozen.open() as f:
        for b, n, l, k, t, spans, edges, offsets in map(json.loads, f):
            loc = (b, n, l, k)
            if loc not in groups:
                continue
            add = set()
            drop = set()
            for r in groups.pop(loc):
                i = int(r["char_offset"])
                if r["next"] not in ("split", "join"):
                    continue
                require(
                    i in offsets
                    and 0 < i < len(t)
                    and (i in edges) == (r["next"] == "join"),
                    "Unsafe edge",
                )
                (add if r["next"] == "split" else drop).add(i)
            state = "blocked" if blocks[loc] else "validate"
            checks[state] += 1
            actual["add"] += len(add)
            actual["remove"] += len(drop)
            print(
                encode(
                    {
                        "location": loc,
                        "source_sha": digest(t.encode()),
                        "add": sorted(add),
                        "remove": sorted(drop),
                        "state": state,
                        "holds": sorted(blocks[loc]),
                        "previous": before.get(loc),
                        "publish": False,
                    }
                ),
                file=dest,
            )
    require(not groups, "Unmatched location")

    def save(name, records):
        with (out / name).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(next(iter(result.values()))))
            w.writeheader()
            w.writerows(records)

    save("decisions.csv", result.values())
    save("sample_review.csv", (result[i] for i in sample))
    save(
        "holds.csv",
        (
            r
            for r in result.values()
            if r["next"] in ("hold", "source_check", "link_prose")
        ),
    )
    report = {
        "actions": decisions,
        "unique_edges": actual,
        "paragraphs": checks,
        "notes": len(notes),
        "sample": len(sample),
        "sample_actions": Counter(result[i]["next"] for i in sample),
        "by_reason": {
            k: Counter(r["next"] for r in result.values() if r["reason"] == k)
            for k in sorted({r["reason"] for r in result.values()})
        },
        "hashes": {p.name: digest(p.read_bytes()) for p in out.iterdir()},
    }
    (out / "summary.json").write_text(json.dumps(report, indent=2))
    print(decisions, actual, checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    dest = parser.parse_args().destination.resolve()
    if dest.exists():
        parser.error("Use a fresh folder")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        build(default, Path(tmp))
        Path(tmp).rename(dest)
