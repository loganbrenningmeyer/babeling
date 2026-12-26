"""Report source evidence separately from cut and cue checks. Offline only."""

import csv
from collections import Counter
from difflib import SequenceMatcher
from itertools import pairwise

from recovery_pass import (
    cases,
    digest,
    dump,
    keyed,
    ledger,
    lines,
    norm,
    off,
    out,
    p,
    quality,
    require,
    setup,
    surface,
)


def audit():
    todo = setup()
    quality.ROOT = out
    asr = {x["h"]: x for x in lines(out / "asr.jsonl")}
    require(len(asr) == len(todo) == 971, "master count")
    with open("quarantine.csv") as f:
        quarantine = {int(x["job"]) for x in csv.DictReader(f)}
    results = list(lines(out / "results.jsonl"))
    require(
        len(results) == len(cases) == 299
        and {x["id"] for x in results} == {x["id"] for x in cases},
        "case coverage",
    )
    details = []
    review = []
    for r in results:
        require(r["version"] == keyed.VERSION, "recipe drift")
        pos = r["tokens"][0]
        total = 0
        cues = []
        scores = []
        flags = set()
        holds = []
        seq = []
        for part, receipt in zip(r["parts"], r["receipts"], strict=True):
            j, state, attempt, h = receipt
            ref = ("original", j, h)
            text = p.texts[ref]
            path = p.review.stores["original"] / h[:2] / h[2:4] / (h + ".flac")
            require(
                digest(path) == h
                and asr[h]["lang"] == r["voice"][:2]
                and state == "accepted",
                "wrong recording",
            )
            lo, hi = part["tokens"]
            require(
                pos == lo < hi and part["master"] == h and part["job"] == j,
                "gap or overlap",
            )
            pos = hi
            if part.get("punctuation"):
                continue
            if j in quarantine or attempt >= 2:
                flags.add("receipt")
            left, right = norm(text), norm(asr[h]["text"])
            score = SequenceMatcher(None, left, right, autojunk=False).ratio()
            scores.append(score)
            d = {
                "job": j,
                "case": r["id"],
                "voice": r["voice"],
                "master": h,
                "requested": text,
                "heard": asr[h]["text"],
                "score": score,
                "exact": left == right,
            }
            review.append(d)
            if "hold" in part:
                holds.append(part["hold"])
                continue
            c = part["clip"]
            item = {
                "tokens": [lo, hi],
                "take": ref,
                "state": "needs_isolation" if part["cut"] else "process",
            }
            require(
                quality.assess(item, {"clips": [c]}, "sentence")[0] == "verified",
                "clip audit",
            )
            if part["cut"]:
                for e in c["checked_edges"]:
                    require(e.get("end_of_master") or e["quiet_ms"] >= 80, "edge")
            starts = c["starts"]
            if part["grouped"]:
                flags.add("grouped")
            marks = (
                p.provider.get(h, r["voice"], text)[0]
                if c["aligner"] == off.M
                else off.timeline(ref, r["voice"], text, c["aligner"])[2]
            )
            i, k = p.locate(text, part["text"]) if part["cut"] else (0, len(marks))
            # A second, timing-only check for whole masters. Never move a cut
            # or replace a valid MFA track. Keep the exact same processed PCM.
            cue_method = c["aligner"]
            if (
                not part["cut"]
                and not part["grouped"]
                and cue_method == off.M
                and (
                    any(b - a < 0.04 - 1e-6 for a, b, _ in marks)
                    or any(
                        b - a < 0.04 * p.RATE
                        for a, b in pairwise(starts + [c["samples"]])
                    )
                )
            ):
                try:
                    _, _, alt, pts, clock = off.timeline(ref, r["voice"], text, off.W)
                    if (
                        clock == off.timeline(ref, r["voice"], text, off.M)[-1]
                        and len(pts) == len(starts) == len(alt)
                        and pts[0] == 0
                        and all(
                            b - a >= 0.04 * p.RATE
                            for a, b in pairwise(pts + [c["samples"]])
                        )
                        and all(
                            b - a >= 0.04 - 1e-6 and prob >= 0.01 for a, b, prob in alt
                        )
                    ):
                        starts, marks, cue_method = pts, alt, off.W
                        d["timing_retry"] = "accepted"
                    else:
                        d["timing_retry"] = "retain_group"
                except ValueError as exc:
                    if str(exc) not in (
                        "invalid_intervals",
                        "word_count",
                        "window_count",
                        "alignment_window",
                        "short_overlap",
                    ):
                        raise
                    d["timing_retry"] = str(exc)
            if any(b - a < 0.04 * p.RATE for a, b in pairwise(starts + [c["samples"]])):
                flags.add("tight_cues")
            if any(b - a < 0.04 - 1e-6 for a, b, _ in marks[i:k]):
                flags.add("compressed")
            cues.extend(
                [[total + t, *tok] for t, tok in zip(starts, c["tokens"], strict=True)]
            )
            seq.append(
                {
                    "sha": c["sha"],
                    "samples": c["samples"],
                    "master": h,
                    "aligner": c["aligner"],
                    "cue_method": cue_method,
                }
            )
            total += c["samples"]
        require(
            pos == r["tokens"][1] or surface(r, pos, r["tokens"][1]) == ".",
            "uncovered speech",
        )
        if not holds:
            require(
                all(a[0] < b[0] for a, b in pairwise(cues)) and cues[-1][0] < total,
                "cue order",
            )
            if any(a[2] > b[1] for a, b in pairwise(cues)):
                flags.add("grouped")
        highlight = (
            "incomplete" if holds else "group" if flags - {"receipt"} else "word"
        )
        if highlight == "group":
            cues = [[0, *r["tokens"]]]
        details.append(
            {
                "id": r["id"],
                "location": r["location"],
                "voice": r["voice"],
                "tokens": r["tokens"],
                "reason": r["reason"],
                "expected": ledger[r["id"]]["old_text"],
                "source": "exact"
                if min(scores) == 1
                else "near"
                if min(scores) >= 0.95
                else "review",
                "minimum_similarity": min(scores),
                "extraction": "hold"
                if holds
                else "cut"
                if any(x["cut"] for x in r["parts"])
                else "whole",
                "holds": holds,
                "highlight": highlight,
                "flags": sorted(flags),
                "sequence": [] if holds else seq,
                "cues": [] if holds else cues,
                "publish": False,
            }
        )
    dump(out / "source-comparison.jsonl", review)
    dump(out / "audit.jsonl", details)
    with (out / "review.csv").open("w") as f:
        w = csv.DictWriter(
            f, fieldnames=[k for k in details[0] if k not in ("sequence", "cues")]
        )
        w.writeheader()
        w.writerows({k: d[k] for k in w.fieldnames} for d in details)
    for key in ["reason", "source", "extraction", "highlight"]:
        print(key, Counter(d[key] for d in details))
    print(Counter((d["source"], d["highlight"]) for d in details))
    print(Counter((d["reason"], d["highlight"]) for d in details))
    print(Counter(h for d in details for h in d["holds"]))
    print(
        Counter(
            (x.get("clip", {}).get("aligner"), x.get("clip", {}).get("stage"))
            for r in results
            for x in r["parts"]
        )
    )


if __name__ == "__main__":
    audit()
