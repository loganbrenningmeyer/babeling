"""Build the private follow-up ledger without changing any 4G artifact."""

import hashlib
import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

from .reconcile_catalog import arabic_plan
from .reuse import approved, key
from .stage4g import verify, write_ledger
from .targeted import RULES, repair


def planner(row, unit):
    if "reviewed_clauses" in unit:
        return unit["reviewed_clauses"], "paired_clauses"
    return arabic_plan(row, unit)


def process(src, dst, lang, info):
    rules = {e["location"]: e for e in RULES if e["lang"] == lang}
    dst.mkdir(parents=True)
    counts = Counter(info["counts"])
    flags = Counter()
    todo = set()
    with (dst / "review.jsonl").open("w") as f:
        for line in (src / "review.jsonl").read_text().splitlines():
            row = json.loads(line)
            if row["location"] in rules:
                todo.add(row["location"])
            else:
                flags.update(row["flags"])
                print(line, file=f)
    if todo != rules.keys():
        raise ValueError("Unexpected review set")
    shutil.copyfile(src / "changes.jsonl", dst / "changes.jsonl")
    digest = hashlib.sha256()
    with (
        (src / "plan.jsonl").open("rb") as stream,
        (dst / "plan.jsonl").open("wb") as out,
        (dst / "changes.jsonl").open("a") as log,
    ):
        for line in stream:
            old = json.loads(line)
            loc = old["location"]
            if loc in rules:
                r = repair(old, rules.pop(loc))
                counts["word_units"] += len(r["words"]) - len(old["words"])
                counts["passage_units"] += sum(
                    len(p.get("reviewed_clauses", [p])) for p in r["narration"]
                )
                counts["held"] -= 1
                for name in ("planned", "narration_planned", "gained"):
                    counts[name] += 1
                print(
                    json.dumps(
                        [
                            loc,
                            [
                                "targeted_reading"
                                if lang == "ja"
                                else "targeted_boundary"
                            ],
                        ]
                    ),
                    file=log,
                )
                line = (
                    json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n"
                ).encode()
            out.write(line)
            digest.update(line)
    if rules:
        raise ValueError("Unmatched decisions")
    info.update(counts=dict(counts), flags=dict(flags), plan_sha=digest.hexdigest())
    info["actions"]["targeted_rows"] = len(todo)


def build(base):
    verify(base)
    result = json.loads((base / "summary.json").read_text())
    if result["stage"] != "4G" or result["launchable"] or result["batch"] != base.name:
        raise ValueError("Expected private 4G")
    choices = approved()
    policy = {
        f: hashlib.sha256(Path(__file__).with_name(f).read_bytes()).hexdigest()
        for f in (
            "targeted.py",
            "targeted.json",
            "stage4h.py",
            "stage4g.py",
            "stage2b.py",
            "focused.py",
            "limits.py",
            "reconcile_catalog.py",
            "reuse.py",
            "clauses.py",
        )
    }
    dest = base.parents[1] / "stage4h" / key(result, policy, sorted(choices.items()))
    if dest.exists():
        verify(dest)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    result.update(stage="4H", batch=dest.name, parent=base.name, targeted_policy=policy)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "catalog"
        for lang, info in result["languages"].items():
            rel = Path(lang) / "catalog"
            process(base / rel, folder / rel, lang, info)
        groups = json.loads((base / "groups.json").read_text())
        write_ledger(base, folder, result, groups, choices, planner)
        folder.rename(dest)
    return dest


if __name__ == "__main__":
    print(build(Path(sys.argv[1]).resolve()))
