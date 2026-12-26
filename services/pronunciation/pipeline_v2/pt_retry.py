"""Private paired Portuguese cap experiment. No production queue writes."""

import base64
import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import expansion

from .pt_worker import stage_worker

# Frozen trial setting, not the current passage budget. Completed receipts can be
# rechecked. A new render reports the current budget and is rejected here.
CAP = 1280


def requests(home):
    with sqlite3.connect(
        (home / "qwen/trial.db").as_uri() + "?mode=ro", uri=True
    ) as db:
        rows = db.execute("""select s.step,r.prompt,a.dispatch from request r join sample s using(id)
        join attempt a on a.request=r.id and a.number=r.attempt-1
        where r.lang='pt' and r.state='quarantine' and r.kind='passage' order by r.id""").fetchall()
    plans = {p["step"]: p for p in json.loads((home / "plans.json").read_text())}
    for step, prompt, raw in rows:
        job = json.loads(raw)
        if (
            job["split"]
            or prompt != plans[step]["spoken"]
            or job["items"][0][3] != prompt
        ):
            raise ValueError("Prompt mismatch")
        yield step, job


def run(home):
    out = home / "pt-1280"
    out.mkdir(exist_ok=True)
    jobs = []
    for step, job in requests(home):
        key = job["id"]
        if not (out / f"{key}.json").exists():
            job["id"] = "pt1280" + key
            jobs.append((step, key, job))
    if not jobs:
        return
    cmd, worker_digest = stage_worker()
    voice = jobs[0][2]["items"][0][0]
    warm = {
        "id": "control",
        "kind": "passage",
        "items": [
            [
                voice,
                "warm",
                voice,
                "Era uma tarde tranquila e todos caminhavam pelo jardim.",
            ]
        ],
        "seed": 14713,
    }
    with subprocess.Popen(
        ["ssh", "-T", "pc", cmd],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as pc:
        pending = None
        for line in pc.stdout:
            route, data = json.loads(line)
            response = {}
            if route == "input":
                response = {"refs": expansion.references("pt"), "batches": [warm]}
            elif route == "next":
                if pending:
                    raise ValueError("Missing clip")
                if jobs:
                    step, key, pending = jobs.pop(0)
                    response = pending
                    metrics = {}
                else:
                    response = {"stop": True}
            elif route == "event" and data["event"] == "batch":
                metrics = data
            elif route == "audio":
                ((v, i, encoded),) = data["clips"]
                if not (
                    pending
                    and pending["id"] == data["test"] == metrics["test"]
                    and [v, i] == pending["items"][0][:2]
                    and metrics["seed"] == pending["seed"]
                    and metrics["token_limit"] == CAP
                    and metrics["options"]["split"] is False
                ):
                    raise ValueError("Unexpected settings")
                raw = base64.b64decode(encoded, validate=True)
                (out / f"{key}.wav").write_bytes(raw)
                (out / f"{key}.json").write_text(
                    json.dumps(
                        {
                            "step": step,
                            "metrics": metrics,
                            "sha256": hashlib.sha256(raw).hexdigest(),
                            "worker": worker_digest,
                        }
                    )
                )
                print(step, v, metrics["durations"], metrics["bad"], flush=True)
                pending = None
            pc.stdin.write(json.dumps(response) + "\n")
            pc.stdin.flush()
        if pc.wait() or pending or jobs:
            raise RuntimeError("Incomplete trial")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
