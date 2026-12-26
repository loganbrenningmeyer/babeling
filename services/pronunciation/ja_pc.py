"""Run the production CUDA code with file transport and the frozen rehearsal plan."""

import base64
import hashlib
import json
import os
import sys
from pathlib import Path

os.environ.update(
    SUITE="catalog",
    MODEL="1.7B",
    HF_HUB_OFFLINE="1",
    SECONDS_LIMIT="7200",
    OMP_NUM_THREADS="3",
)
import worker

plan = Path(sys.argv[1]).read_bytes()
manifest = json.loads(plan)
folder = Path("audio")
folder.mkdir(exist_ok=True)
pin = Path(sys.argv[1] + ".sha256")
sha = hashlib.sha256(plan + Path(worker.__file__).read_bytes()).hexdigest()
if pin.exists() and pin.read_text() != sha:
    raise ValueError("plan drift")
pin.write_text(sha)
refs = {}
for v in manifest["voices"]:
    raw = Path(v["id"] + ".wav").read_bytes()
    if hashlib.sha256(raw).hexdigest() != v["sha256"]:
        raise ValueError("reference")
    refs[v["id"]] = [base64.b64encode(raw).decode(), v["ref_text"], "Japanese"]
batches = []
for i, b in enumerate(manifest["batches"]):
    items = [[b["voice"], k, b["voice"], t] for k, t in b["texts"].items()]
    if not items or all((folder / (x[1] + ".wav")).exists() for x in items):
        continue
    kind = "word" if "word" in items[0][1].split("-") else "passage"
    batches.append(
        {"id": "j" + str(i), "items": items, "kind": kind, "seed": b["seed"]}
    )


def request(route, data):
    if route == "input":
        return json.dumps({"batches": batches, "refs": refs})
    if route == "event":
        with open(sys.argv[1] + ".events", "a") as f:
            f.write(json.dumps(data) + "\n")
    elif route == "audio":
        for voice, k, payload in data["clips"]:
            p = folder / (k + ".wav")
            if not p.exists():
                tmp = p.with_suffix(".part")
                tmp.write_bytes(base64.b64decode(payload, validate=True))
                tmp.replace(p)
    else:
        raise ValueError(route)


worker.request = request
if batches:
    worker.run()
