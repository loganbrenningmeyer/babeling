"""Prepare held cuts locally or run their pinned manifest in an isolated PC folder."""

import base64
import fcntl
import hashlib
import json
import os
import sys
from pathlib import Path


def sha(b):
    return hashlib.sha256(b).hexdigest()


def prepare(root):
    import sentence_queue as q

    q.release()
    refs = json.loads((q.pilot / "optimize/abc/private/input").read_text())["refs"]
    summary = json.loads((root / "summary.json").read_text())

    def rows(name):
        b = (root / name).read_bytes()
        if sha(b) != summary["files"][name]:
            raise ValueError(name)
        return map(json.loads, b.splitlines())

    cuts = {c["id"]: c for c in rows("cuts.jsonl") if c["status"] == "hold"}
    jobs = {}
    for r in rows("overlay.jsonl"):
        for s in r["sentences"]:
            k = s.get("candidate")
            if k not in cuts:
                continue
            c = cuts[k]
            v, t, lang = r["voice"], s["text"], r["location"][2]
            if (
                k in jobs
                or (v, r["location"], s["tokens"], s["parent"], s["state"])
                != (c["voice"], c["location"], c["tokens"], c["ref"], "needs_isolation")
                or q.identity(lang, v, t) != k
            ):
                raise ValueError(k)
            jobs[k] = [v, k, v + "w" if v == "esESm12-v1" else v, t]
    if not jobs or jobs.keys() != cuts.keys():
        raise ValueError("coverage")
    plan = {
        "release": q.RUN,
        "worker": sha(Path(__file__).with_name("worker.py").read_bytes()),
        "items": sorted(jobs.values(), key=lambda x: len(x[3])),
        "refs": {v: refs[v] for v in sorted({j[2] for j in jobs.values()})},
    }
    raw = json.dumps(plan, ensure_ascii=False).encode()
    Path("repair.json").write_bytes(raw)
    print(len(jobs), sha(raw))


def run(pin):
    os.environ.update(
        SUITE="catalog",
        MODEL="1.7B",
        HF_HUB_OFFLINE="1",
        ATTENTION="sdpa",
        OMP_NUM_THREADS="2",
        SECONDS_LIMIT="7200",
    )
    import worker

    with open("lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        execute(worker, pin)


def execute(worker, pin):
    raw = Path("repair.json").read_bytes()
    plan = json.loads(raw)
    if sha(raw) != pin or sha(Path(worker.__file__).read_bytes()) != plan["worker"]:
        raise ValueError("manifest drift")
    out = Path("audio")
    out.mkdir(exist_ok=True)
    events = {}

    def done(j):
        p = out / (j[1] + ".json")
        if not p.exists():
            return False
        r = json.loads(p.read_text())
        if r["pin"] != pin or r["sha"] != sha(p.with_suffix(".wav").read_bytes()):
            raise ValueError(p)
        return True

    def request(route, data):
        if route == "input":
            return json.dumps({"refs": plan["refs"], "batches": batches})
        if route == "event":
            if data["event"] == "batch":
                events[data["test"]] = data
            return
        if route != "audio":
            raise ValueError(route)
        e = events[data["test"]]
        if not e["non_streaming"] or e["options"].get("split"):
            raise ValueError("mode")
        for v, k, b in data["clips"]:
            i = e["keys"].index([v, k])
            if e["bad"][i]:
                continue
            wav = base64.b64decode(b, validate=True)
            p = out / k
            for ext, content in [
                (".wav", wav),
                (
                    ".json",
                    json.dumps(
                        {"pin": pin, "sha": sha(wav), "batch": e, "index": i}
                    ).encode(),
                ),
            ]:
                tmp = p.with_suffix(".tmp")
                tmp.write_bytes(content)
                tmp.replace(p.with_suffix(ext))

    worker.request = request
    for attempt in range(3):
        items = [j for j in plan["items"] if not done(j)]
        if not items:
            return
        size = 1 if attempt else 5
        batches = [
            {
                "id": f"r{attempt}_{i}",
                "items": items[i : i + size],
                "kind": plan.get("kind", "passage"),
                "seed": 14713 + attempt * 10000 + i,
            }
            for i in range(0, len(items), size)
        ]
        worker.run()
    if not all(map(done, plan["items"])):
        raise ValueError("quarantined clips")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]))
    else:
        run(sys.argv[1])
