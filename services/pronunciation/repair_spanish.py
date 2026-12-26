"""Prepare only the attested Lazarillo correction, with separate word and sentence batches."""

import json
from pathlib import Path

import sentence_queue as q
from local_repair import sha
from spoken import prompt

base = Path(__file__).resolve().parents[2] / "work/split-reconciliation"
root = base / "integration/repair189"


def prepare():
    q.release()
    refs = json.loads((q.pilot / "optimize/abc/private/input").read_text())["refs"]
    rows = [
        r
        for r in map(json.loads, (base / "autonomous/trial/ledger.jsonl").open())
        if r["index"] == 189
    ]
    for kind in ("word", "passage"):
        items = []
        for r in rows:
            v = r["voice"]
            (d,) = r["alternatives"]
            if (
                r["location"] != ["lazarillo", 35, "es", 3]
                or r["tokens"] != [311, 369]
                or not r["old_text"].startswith("êbase a mis pajas ")
                or d["text"] != "Íbase" + r["old_text"][5:]
                or q.identity("es", v, d["text"]) != d["id"]
            ):
                raise ValueError("source drift")
            t = "Íbase" if kind == "word" else d["text"]
            ref = v + "w" if v + "w" in refs else v
            spoken = prompt("es", kind, t, v, 0)
            if kind == "word" and ref != v:
                spoken += "."
            items.append([v, q.identity("es", v, t), ref, spoken])
        if len(items) != 4 or len({i[0] for i in items}) != 4:
            raise ValueError("coverage")
        plan = {
            "release": q.RUN,
            "worker": sha(Path(__file__).with_name("worker.py").read_bytes()),
            "kind": kind,
            "items": items,
            "refs": {i[2]: refs[i[2]] for i in items},
        }
        path = root / kind
        path.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(plan, ensure_ascii=False).encode()
        (path / "repair.json").write_bytes(raw)
        (path / "pin").write_text(sha(raw))


if __name__ == "__main__":
    prepare()
