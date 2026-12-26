"""Verify PC receipts, align private masters and rehearse whole-clip reader mappings."""

import json
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import process_selection as renderer
import quality
from integrate_campaign import dump, lines

import fleet
import sentence_queue as q
from local_repair import sha
from repair_first import require


def check(root, integrated):
    os.environ["B4_MFA_LOCAL_ONLY"] = "1"
    raw = (root / "repair.json").read_bytes()
    plan = json.loads(raw)
    q.release()
    require(
        plan["release"] == q.RUN
        and sha(Path(fleet.__file__).with_name("worker.py").read_bytes())
        == plan["worker"],
        "release",
    )
    refs = json.loads((q.pilot / "optimize/abc/private/input").read_text())["refs"]
    require(all(refs[k] == v for k, v in plan["refs"].items()), "voice drift")
    info = json.loads((integrated / "summary.json").read_text())
    for f in ["overlay.jsonl", "cuts.jsonl"]:
        require(sha((integrated / f).read_bytes()) == info["files"][f], "mapping drift")
    targets = {
        c["id"]: c for c in lines(integrated / "cuts.jsonl") if c["status"] == "hold"
    }
    rows = {
        s["candidate"]: (r, s)
        for r in lines(integrated / "overlay.jsonl")
        for s in r["sentences"]
        if s.get("candidate") in targets
    }
    jobs = {j[1]: j for j in plan["items"]}
    require(
        jobs.keys() == rows.keys() == targets.keys()
        and len(jobs) == len(plan["items"]),
        "coverage",
    )
    stores = {"local-repair": root / "masters"}
    renderer.init_words(stores, root)
    quality.ROOT = root
    renderer.provider = renderer.mfa_provider.Provider(root, stores)
    renderer.recipe = sha(raw)
    renderer.db = sqlite3.connect(":memory:")
    renderer.db.execute("create table clip(id text primary key, body text)")
    renderer.texts = {}
    records = []
    todo = []
    for v, k, ref, t in jobs.values():
        r, s = rows[k]
        require(
            v == r["voice"]
            and t == s["text"]
            and k == q.identity(r["location"][2], v, t)
            and ref == (v + "w" if v == "esESm12-v1" else v),
            "identity",
        )
        receipt = json.loads((root / "audio" / (k + ".json")).read_bytes())
        wav = (root / "audio" / (k + ".wav")).read_bytes()
        b = receipt["batch"]
        i = receipt["index"]
        require(
            receipt["pin"] == sha(raw)
            and receipt["sha"] == sha(wav)
            and b["keys"][i] == [v, k]
            and not b["bad"][i]
            and b["non_streaming"]
            and not b["options"].get("split")
            and b["model"] == "1.7B",
            "receipt",
        )
        reason, audio, seconds = fleet.checked(wav, "passage", t)
        cap = min(
            575, round(95 + 1.55 * max(len(jobs[key][3]) for _, key in b["keys"]))
        )
        record = {
            "id": k,
            "voice": v,
            "reference": ref,
            "text": t,
            "seconds": seconds,
            "location": r["location"],
            "tokens": s["tokens"],
            "block": s["block"],
            "replaces": targets[k]["ref"],
            "seed": b["seed"],
        }
        records.append(record)
        if reason or seconds >= cap / 12.5 - 0.15:
            record.update(hold=reason or "near_limit")
            continue
        h = sha(audio)
        fleet.save(stores["local-repair"] / h[:2] / h[2:4] / (h + ".flac"), audio)
        take = ("local-repair", k, h)
        renderer.voices[take] = v
        renderer.texts[take] = t
        record["take"] = take
        todo.append((take, v, t))
    print("technical", len(todo), flush=True)
    renderer.provider.prepare(todo)
    for x in records:
        if "hold" in x:
            continue
        r, s = rows[x["id"]]
        item = {
            "tokens": s["tokens"],
            "text": x["text"],
            "state": "process",
            "take": x["take"],
            "timeline": renderer.MFA,
        }
        try:
            clip = renderer.clip_for(r, item, False)
            status, reason = quality.assess(item, {"clips": [clip]}, "sentence")
            require(status == "verified", reason)
            x.update(clip=clip)
        except ValueError as exc:
            x.update(hold=str(exc))
    dump(root / "staged.jsonl", records)
    print(Counter(x.get("hold", "verified") for x in records))


if __name__ == "__main__":
    os.umask(0o077)
    check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
