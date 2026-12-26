"""Offline, idempotent QC of downloaded PC renders. Keep all originals."""

import hashlib
import json
import sys
from pathlib import Path

from fleet import checked
from ja_check import error, hit, norm, reasons, retry
from japanese import kana


def audit(folder):
    def load(name):
        p = folder / name
        return json.loads(p.read_text()) if p.exists() else {}

    plan = load("full.json")
    if not plan:
        raise ValueError("full.json")
    rows = list(
        map(json.loads, (folder.parent / "draft.jsonl").read_bytes().splitlines())
    )
    from ja_release import batches

    if plan["batches"] != list(batches(rows, plan["voices"])):
        raise ValueError("changed inputs")
    from ja_stage import digest, version

    expected = {
        digest([version, v["sha256"], x["ja"], x["katakana"]]): (
            x["full"],
            x["hiragana"],
        )
        for v in plan["voices"]
        for row in rows
        for x in row.get("parts", [row])
    }
    screen = load("asr.json")
    audit = load("second.json")
    bad = set()
    for log in folder.glob("*.json.events"):
        for line in log.read_text().splitlines():
            event = json.loads(line)
            if event["event"] == "batch":
                bad.update(
                    k
                    for (_, k), fail in zip(event["keys"], event["bad"], strict=True)
                    if fail
                )

    def check(name, prompt, kind, target, line):
        p = folder / "audio" / (name + ".wav")
        if not p.exists() or name not in screen or name not in audit:
            return
        raw = p.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if screen[name]["sha"] != sha or audit[name]["sha"] != sha:
            raise ValueError("stale " + name)
        qc, _, sec = checked(raw, kind, prompt)
        if name in bad:
            qc = qc or "worker flag"
        s = screen[name]["heard"]
        a = audit[name]["heard"]
        n = len(norm(target))
        take = {
            "qc": qc,
            "seconds": sec,
            "rate": n / sec,
            "screenRate": error(target, s, line) / n,
            "screenHit": line or hit(target, s, False),
            "ending": norm(target)[-3:] == norm(s)[-3:],
        }
        why = reasons(take, line)
        if error(target, a, line) / n > (0.23 if line else 0):
            why.append("audit disagreement")
        return {"sha": sha, "why": why, "retry": retry(take, line)}

    records = {}
    fallback = []
    for b in plan["batches"]:
        prompts = {}
        for k, t in b["texts"].items():
            key, kind, _ = k.split("-")
            line = kind == "passage"
            target, alt = expected[key] if line else (kana(t), t + "。")

            first = check(k, t, kind, target, line)
            if first is None:
                continue
            record = {
                "original": first,
                "state": "quarantine" if first["why"] else "staged",
            }
            if first["retry"]:
                name = k.removesuffix("guided") + "retry"
                prompts[name] = alt
                record["alternative"] = check(name, alt, kind, target, line)
                record["state"] = "quarantine"
            records[key] = record
        if prompts:
            fallback.append(dict(b, texts=prompts, seed=b["seed"] + 1000))
    total = sum(len(b["texts"]) for b in plan["batches"])
    print(
        len(records),
        "of",
        total,
        "processed;",
        sum(r["state"] == "quarantine" for r in records.values()),
        "quarantined",
    )
    (folder / "receipts.json").write_text(json.dumps(records))
    if len(records) == total:
        retryplan = dict(plan, batches=fallback)
        if (folder / "fallback.json").exists() and load("fallback.json") != retryplan:
            raise ValueError("retry drift")
        (folder / "fallback.json").write_text(json.dumps(retryplan, ensure_ascii=False))


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
