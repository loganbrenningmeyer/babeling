"""Compare extended Qwen tests to same-profile controls without approving sources."""

import json
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from .limits import qwen_budget
from .trial_report import collect, render


def normalize(t):
    return "".join(
        c for c in unicodedata.normalize("NFKC", t.casefold()) if c.isalnum()
    )


def score(target, heard):
    # Align the last 20 normalized symbols independently of middle errors.
    tail = target[-20:]
    match = SequenceMatcher(None, tail, heard[-20:], autojunk=False)
    repeats = [heard[i : i + 14] for i in range(max(0, len(heard) - 13))]
    excess = any(heard.count(x) > max(1, target.count(x)) for x in set(repeats))
    return round(match.ratio(), 3), excess


def report(home):
    from ja_stage import phonetic

    prior = home.parents[1] / "rehearsal" / home.name
    bench = home.parents[1] / "stage2a" / home.name / "benchmark.jsonl"
    extra = [
        p for file in home.glob("*/probes.json") for p in json.loads(file.read_text())
    ]
    targets = {
        (p["language"], p["step"]): p["target"]
        for p in [*map(json.loads, bench.read_bytes().splitlines()), *extra]
    }
    rows = []
    for folder, plans in [(prior, []), (home, extra)]:
        for row in collect(folder, plans):
            lang = row["lang"]
            if lang == "ar" or row["step"] < 6:
                continue
            row["file"] = str(
                (folder / row["file"]).relative_to(home)
                if folder == home
                else Path("../..") / "rehearsal" / home.name / row["file"]
            )
            row["budget_seconds"] = round(
                qwen_budget(lang, row["text"])["reject_at_seconds"], 2
            )
            if lang == "ja":
                target = targets[lang, row["step"]]
                heard = phonetic(row["heard"]) if row["heard"].strip() else ""
            else:
                target = normalize(row["text"])
                heard = normalize(row["heard"])
            row["tail_similarity"], row["repeat_flag"] = score(target, heard)
            diff = SequenceMatcher(None, target, heard, autojunk=False)
            row["longest_unmatched"] = max(
                (i2 - i1 for tag, i1, i2, _, _ in diff.get_opcodes() if tag != "equal"),
                default=0,
            )
            row["tail_target"] = target[-20:]
            row["tail_heard"] = heard[-20:]
            rows.append(row)
    if rows:
        render(home, rows)


if __name__ == "__main__":
    report(Path(sys.argv[1]).resolve())
