"""Reconcile frozen Stage 4G holds with paired listening evidence, read-only."""

import csv
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from arabic import scan
from prepare import root, roster

from ..attempts import inspect_audio
from ..catalog_results import compare, writecsv
from ..limits import qwen_budget
from ..pt_retry import CAP, requests
from ..reuse import lookup
from ..stage4g import sha, verify


def read(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def reconcile(g):
    approval = json.loads(
        Path(__file__).parents[1].joinpath("pt_listened.json").read_text()
    )
    if g.name != approval["snapshot"]:
        raise ValueError("Listening approval belongs to another snapshot")
    verify(g)
    h = g.parents[1] / "rehearsal-4g" / g.name
    out = h / "remaining"
    out.mkdir(exist_ok=True)
    profiles = json.loads((g / "summary.json").read_text())["profiles"]
    plans = {
        p["step"]: p for p in json.loads((g / "reports/monitored.json").read_text())
    }
    takes = {
        (int(r["step"]), r["voice"]): r
        for r in read(h / "results.csv")
        if r["category"] == "Long passages"
    }
    with closing(
        sqlite3.connect((h / "qwen/trial.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        original = {
            k: json.loads(m)
            for k, m in db.execute(
                "select lease,metrics from attempt where metrics is not null"
            )
        }
    seen = set()
    for step, job in requests(h):
        k = job["id"]
        voice = job["items"][0][0]
        record = json.loads((h / "pt-1280" / f"{k}.json").read_text())
        raw = (h / "pt-1280" / f"{k}.wav").read_bytes()
        r = takes[step, voice]
        if (
            r["status"] != "Quarantined"
            or record["sha256"] != sha(raw)
            or approval["approved_wav"].get(sha(raw)) != r["location"]
            or record["metrics"]["keys"] != [job["items"][0][:2]]
            or plans[step]["spoken"] != job["items"][0][3]
        ):
            raise ValueError("Listening evidence mismatch")
        reason, data = inspect_audio("pt", job, raw, record["metrics"], CAP)
        if reason or not data:
            raise ValueError(reason)
        if not inspect_audio(
            "pt", job, (h / "qwen" / f"{k}.wav").read_bytes(), original[k], CAP
        )[0]:
            raise ValueError("Failed original accepted")
        seen.add(sha(raw))
        r.update(
            status="Listened",
            sha256=sha(raw),
            flags="",
            seconds=record["metrics"]["durations"][0],
        )
    if seen != set(approval["approved_wav"]):
        raise ValueError("Missing approvals")
    for step, p in plans.items():
        lang = p["language"]
        for voice, profile in profiles[lang].items():
            r = takes[step, voice]
            if (
                r["location"] != p["source"]
                or r["flags"]
                or r["status"] not in ("Review", "Listened")
            ):
                raise ValueError("Unresolved rehearsal")
            r["next_cap"] = qwen_budget(lang, p["spoken"])["max_new_tokens"]
            r["next_lookup"] = lookup(lang, voice, profile, "passage", p)
    packets = read(g / "reports/review-packets.csv")
    if {
        (r["language"], r["locations"])
        for r in packets
        if r["task"] == "Rehearse whole take"
    } != {(p["language"], p["source"]) for p in plans.values()}:
        raise ValueError("Rehearsal coverage mismatch")
    writecsv(out / "rehearsed.csv", list(takes.values()))
    writecsv(
        out / "text-review.csv",
        [r for r in packets if r["task"] != "Rehearse whole take"],
    )
    audio_review(h)
    _, missing = scan(root / "work/catalog-portuguese", roster(), "pt")
    writecsv(out / "missing.csv", [{"book": b, "page": p} for b, p in missing])
    print(out)


def audio_review(h):
    out = h / "remaining"
    attempts = read(h / "attempts.csv")
    pending = []
    resolved = []
    for r in read(h / "results.csv"):
        if r["category"] != "Joined passages" or not r["flags"]:
            continue
        if (
            r["language"] == "ar"
            and r["location"] == "the-great-gatsby:6:0:1 + the-great-gatsby:6:0:2"
            and r["flags"] == "check ending"
            and r["status"] == "Review"
        ):
            rows = [
                a
                for a in attempts
                if a["step"] == r["step"]
                and a["voice"] == r["voice"]
                and a["accepted"] == "True"
            ]
            if len(rows) == 1:
                a = rows[0]
                name = "نِيُويُورْك"
                if (
                    name in a["prompt"]
                    and a["heard"].count("New York") == 1
                    and sha((h / a["file"]).read_bytes()) == a["sha256"]
                ):
                    heard = a["heard"].replace("New York", name)
                    ratio, tail, repeat, *_ = compare(
                        {"language": "ar", "spoken": a["prompt"]}, heard
                    )
                    if tail >= 0.7 and ratio >= 0.8 and not repeat:
                        resolved.append(
                            dict(
                                r,
                                reason="Equivalent place name spelling",
                                normalized_tail=tail,
                                original_transcript=a["heard"],
                            )
                        )
                        continue
        pending.append(r)
    writecsv(out / "audio-review.csv", pending)
    writecsv(out / "transcript-resolutions.csv", resolved)


if __name__ == "__main__":
    reconcile(Path(sys.argv[1]).resolve())
