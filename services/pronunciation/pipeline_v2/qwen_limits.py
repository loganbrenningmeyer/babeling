"""Explicitly isolated Stage 3C length tests. Never promote held draft readings."""

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

from expansion import OUT
from prepare import here

from .limits import qwen_budget
from .rehearse import run_plans
from .reuse import profiles


def run(stage, lang, edge=False):
    raw = (stage / "summary.json").read_bytes()
    info = json.loads(raw)
    if (
        stage.name != hashlib.sha256(raw).hexdigest()
        or info["stage"] != "2A"
        or lang not in ("ja", "ko", "pt")
    ):
        raise ValueError("Expected a frozen Stage 2A snapshot and Qwen language")
    for name in ("worker.py", "fleet.py", "pipeline_v2/limits.py"):
        if (
            hashlib.sha256((here / name).read_bytes()).hexdigest()
            != info["policy"][name]
        ):
            raise ValueError("worker drift")
    data = (stage / "benchmark.jsonl").read_bytes()
    if hashlib.sha256(data).hexdigest() != info["files"]["benchmark.jsonl"]:
        raise ValueError("benchmark drift")
    probes = [p for p in map(json.loads, data.splitlines()) if p["language"] == lang]
    control = next(p for p in probes if p["step"] == 2)
    if lang == "ja":
        drafts = list(
            map(json.loads, (OUT / "ja/readings/draft.jsonl").read_text().splitlines())
        )
        plans = []
        for step, length in enumerate((150, 224, 288), 7):
            d = next(
                r
                for r in drafts
                if len(r["katakana"] or "") == length
                and r["full"]
                and r["holds"] == [[0, "manual passage review"]]
                and r["katakana"].endswith("。")
                and r["katakana"].count("。") == 1
            )
            t = d["katakana"]
            plans.append(
                {
                    "language": lang,
                    "step": step,
                    "spoken": t,
                    "target": d["full"],
                    "alternate": d["hiragana"],
                    "allow_split": False,
                    "batch_size": 1,
                    "review_only": True,
                    "source": d["key"],
                    "budgets": {
                        v: ["draft", qwen_budget(lang, t)] for v in profiles(lang)
                    },
                }
            )
    else:
        prior = stage.parents[1] / "rehearsal" / stage.name / "qwen/trial.db"
        with sqlite3.connect(prior.as_uri() + "?mode=ro", uri=True) as db:
            if (
                db.execute(
                    "select count(*) from request r join sample s using(id) where s.lang=? and step=9 and state='review'",
                    (lang,),
                ).fetchone()[0]
                != 2
            ):
                raise ValueError("Need paired control")
        plans = [
            p for p in probes if p["step"] in {"ko": [10], "pt": [12, 15, 17]}[lang]
        ]
    if edge:
        if lang != "pt":
            raise ValueError("Portuguese extension only")
        previous = stage.parents[1] / "limits" / stage.name / lang / "trial.db"
        with sqlite3.connect(previous.as_uri() + "?mode=ro", uri=True) as db:
            if (
                db.execute(
                    "select count(*) from request join sample using(id) where step=17 and state='review'"
                ).fetchone()[0]
                != 2
            ):
                raise ValueError("Need both 618-character takes")
        plans = [p for p in probes if p["step"] == 18]
    if not plans or not all(p["review_only"] for p in plans):
        raise ValueError("Unexpected stress probes")
    home = stage.parents[1] / "limits" / stage.name / ("pt-edge" if edge else lang)
    home.mkdir(parents=True, exist_ok=True)
    manifest = home / "probes.json"
    frozen = json.dumps(plans, ensure_ascii=False, sort_keys=True)
    if manifest.exists() and manifest.read_text() != frozen:
        raise ValueError("Probe drift")
    manifest.write_text(frozen)
    run_plans(home, plans, "qwen", info, control)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2], "--edge" in sys.argv[3:])
