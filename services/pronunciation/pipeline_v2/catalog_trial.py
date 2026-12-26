"""Offline, resumable rehearsal for the reviewed 4G catalog. No queue promotion."""

import json
import sys
from pathlib import Path

from prepare import here

from .limits import qwen_budget, silma_budget
from .rehearse import run_plans
from .reuse import lookup, profiles
from .stage4 import frozen, sha
from .stage4g import verify


def trial(home):
    verify(home)
    meta = json.loads((home / "summary.json").read_text())
    if meta["stage"] != "4G" or meta["launchable"]:
        raise ValueError("Expected private 4G")
    folder = home.parents[1] / "rehearsal-4g" / home.name
    stage = home.parents[1] / "stage2a" / meta["input"]
    info = frozen(stage)
    for f in (
        "worker.py",
        "silma_worker.py",
        "arabic_policy.py",
        "fleet.py",
        "pipeline_v2/limits.py",
    ):
        if sha((here / f).read_bytes()) != info["policy"][f]:
            raise ValueError(f)
    raw = (stage / "benchmark.jsonl").read_bytes()
    if sha(raw) != info["files"]["benchmark.jsonl"]:
        raise ValueError("Changed control")
    controls = {
        r["language"]: r for r in map(json.loads, raw.splitlines()) if r["step"] == 2
    }
    voices = {l: profiles(l) for l in meta["profiles"]}
    if json.loads(json.dumps(voices)) != meta["profiles"]:
        raise ValueError("Profile drift")
    plans = json.loads((home / "reports/monitored.json").read_text())
    for p in plans:
        lang = p["language"]
        if not p["review_only"] or p["lookups"] != {
            v: lookup(lang, v, profile, "passage", p)
            for v, profile in voices[lang].items()
        }:
            raise ValueError("Prompt drift")
    for g in json.loads((home / "groups.json").read_text()):
        if len(g["members"]) < 2:
            continue
        lang = g["language"]
        for n, p in enumerate(g["pieces"]):
            budgets = {
                v: [
                    "joined",
                    silma_budget(p["spoken"], v)
                    if lang == "ar"
                    else qwen_budget(lang, p["spoken"]),
                ]
                for v in voices[lang]
            }
            plans.append(
                {
                    "language": lang,
                    "step": len(plans) + 1,
                    "spoken": p["spoken"],
                    "target": p.get("target"),
                    "alternate": p.get("alternate"),
                    "source": g["id"],
                    "piece": n,
                    "pause": p.get("pause", 0),
                    "review_only": True,
                    "batch_size": 1,
                    "allow_split": False,
                    "budgets": budgets,
                }
            )
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "plans.json"
    frozen_plans = json.dumps(plans, sort_keys=True, ensure_ascii=False, indent=2)
    if path.exists() and path.read_text() != frozen_plans:
        raise ValueError("Rehearsal drift")
    path.write_text(frozen_plans)
    for mode in ("qwen", "ar"):
        subset = [p for p in plans if (p["language"] == "ar") == (mode == "ar")]
        print(mode, len(subset) * 2, flush=True)
        run_plans(
            folder / mode,
            subset,
            mode,
            info,
            controls[subset[0]["language"]],
            independent=True,
        )


if __name__ == "__main__":
    trial(Path(sys.argv[1]).resolve())
