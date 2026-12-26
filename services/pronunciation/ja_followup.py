"""Prepare one bounded retry or temperature control from the frozen CUDA plan."""

import json
import sys
from pathlib import Path

out = Path("outputs/ja-cuda")
mode = sys.argv[1]
if mode not in ("fallback", "temp"):
    raise SystemExit("fallback | temp")
manifest = json.loads((out / "plan.json").read_text())
cases = json.loads((out / "cases.json").read_text())
todo = (
    set(json.loads((out / "retry.json").read_text())) if mode == "fallback" else set()
)
batches = []
for b in manifest["batches"]:
    keys = list(b["texts"])
    if not keys[0].endswith("-guided"):
        continue
    if mode == "temp":
        if "-passage-" not in keys[0] or b["seed"] > 4283:
            continue
        batches.append(
            dict(
                b,
                temperature=0.85,
                texts={
                    k.removesuffix("-guided") + "-temp": v
                    for k, v in b["texts"].items()
                },
            )
        )
    else:
        prompts = {}
        for k, t in b["texts"].items():
            key = k.removesuffix("-guided")
            if key not in todo:
                continue
            i = int(key.split("-")[-2])
            prompts[key + "-retry"] = (
                t + "。" if key.endswith("-word") else cases[i]["hiragana"]
            )
            todo.remove(key)
        if prompts:
            batches.append(dict(b, seed=b["seed"] + 1000, texts=prompts))
if todo:
    raise ValueError(todo)
manifest["batches"] = batches
p = out / (mode + ".json")
if p.exists() and json.loads(p.read_text()) != manifest:
    raise ValueError("plan drift")
p.write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
print(mode, sum(len(b["texts"]) for b in batches))
