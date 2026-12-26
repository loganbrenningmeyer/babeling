"""Offline review handoff. Run with python -m pipeline_v2.reports.preparation STAGE4D."""

import hashlib
import json
import sys
from pathlib import Path

from ..assessment import damaged
from ..clauses import seconds
from ..context_catalog import replacement
from ..limits import qwen_budget
from ..reuse import lookup
from ..review_catalog import digest


def probe(lang, row, p, voices):
    if (
        lang not in ("ko", "pt", "ja")
        or row["holds"]
        or p["holds"] != ["monitored_whole"]
    ):
        return None
    if not p["spoken"] or (
        lang == "ja" and not (p.get("alternate") and p.get("target"))
    ):
        raise ValueError("Incomplete probe")
    budget = qwen_budget(lang, p["spoken"])
    if p.get("alternate"):
        budget["alternate"] = qwen_budget(lang, p["alternate"])
    return {
        "language": lang,
        "source": row["location"],
        "target_sha": row["target_sha"],
        "span": p["span"],
        "spoken": p["spoken"],
        "target": p.get("target"),
        "alternate": p.get("alternate"),
        "allow_split": False,
        "batch_size": 1,
        "review_only": True,
        "budgets": {v: ["monitored_whole", budget] for v in voices},
        "lookups": {
            v: lookup(lang, v, profile, "passage", p) for v, profile in voices.items()
        },
    }


def neighbor(lang, left, right, decisions):
    a, b = left["location"], right["location"]
    if b not in left["neighbors"] or a not in right["neighbors"]:
        return None
    if not any(
        "check_neighbor" in p["holds"] for r in (left, right) for p in r["narration"]
    ):
        return None
    token = digest(
        [lang, a, b, left["text"], right["text"], left["source"], right["source"]]
    )
    labels = [x.get(token) for x in decisions]
    result = {
        "language": lang,
        "locations": [a, b],
        "texts": [left["text"], right["text"]],
        "sources": [left["source"], right["source"]],
        "votes": labels,
        "review_only": True,
        "action": "review",
    }
    if a.rsplit(":", 1)[0] != b.rsplit(":", 1)[0]:
        result.update(action="check paragraph boundary")
        return result
    if labels != ["J", "J"] or any(
        r["holds"] or len(r["narration"]) != 1 or r["status"] != "held"
        for r in (left, right)
    ):
        return result
    parts = [r["narration"][0] for r in (left, right)]
    if any(
        set(p["holds"]) - {"long_prompt", "check_neighbor"} or not p["spoken"]
        for p in parts
    ):
        return result
    if "possible_split_word" in left["neighbors"][b]:
        return result
    sep = "" if lang == "ja" else " "
    prompt = sep.join(p["spoken"] for p in parts)
    spans = [p["span"] for p in parts]
    result.update(prompt=prompt, reader_spans=spans, action="check joint take")
    if lang == "ar":
        result["estimated_seconds"] = seconds(prompt)
        if seconds(prompt) > 12:
            result["action"] = "plan Arabic clause breaks"
    else:
        result["budget"] = qwen_budget(lang, prompt)
        if lang == "ja":
            result["action"] = "recheck combined Japanese reading"
        elif not result["budget"]["fits"]:
            result["action"] = "over budget"
    return result


def prepare(home):
    manifest = json.loads((home / "summary.json").read_text())
    if manifest["stage"] not in ("4D", "4E", "4F", "4G") or manifest["launchable"]:
        raise ValueError("Expected private 4D, 4E or 4F build")
    folder = Path(__file__).resolve().parents[1]
    decisions = []
    for file in ("catalog_decisions.json", "retries.json"):
        raw = (folder / file).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["policy"][file]:
            raise ValueError(file)
        decisions.append(json.loads(raw)["edge"])
    change = damaged if manifest["stage"] in ("4E", "4F", "4G") else replacement
    products = {
        "source-patches": [],
        "linked-boundaries": [],
        "monitored": [],
        "over-budget": [],
    }
    for lang, info in manifest["languages"].items():
        previous = None
        checksum = hashlib.sha256()
        with (home / lang / "catalog/plan.jsonl").open("rb") as lines:
            for line in lines:
                checksum.update(line)
                r = json.loads(line)
                if previous and (item := neighbor(lang, previous, r, decisions)):
                    products["linked-boundaries"].append(item)
                previous = r
                if corrected := change(lang, r):
                    products["source-patches"].append(
                        {
                            "language": lang,
                            "location": r["location"],
                            "source": r["source"],
                            "before": r["text"],
                            "expected_sha256": r["target_sha"],
                            "blocked": "source_corruption" in r["holds"],
                            "after": corrected,
                            "rebuild_reading": True,
                        }
                    )
                if r["status"] != "held":
                    continue
                for part in r["narration"]:
                    item = probe(lang, r, part, manifest["profiles"][lang])
                    if not item:
                        continue
                    budgets = [b for _, b in item["budgets"].values()]
                    safe = all(
                        b["fits"] and b.get("alternate", {}).get("fits", True)
                        for b in budgets
                    )
                    products["monitored" if safe else "over-budget"].append(item)
        if checksum.hexdigest() != info["plan_sha"]:
            raise ValueError(lang)
    out = home / "reports"
    out.mkdir(exist_ok=True)
    for step, p in enumerate(products["monitored"], 1):
        p["step"] = step
    for name, items in products.items():
        (out / (name + ".json")).write_text(
            json.dumps(items, ensure_ascii=False, indent=2)
        )
        print(name, len(items))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
