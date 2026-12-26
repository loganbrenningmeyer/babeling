"""Bounded local GPU rehearsal on a PC with staged pinned dependencies."""

import argparse
import base64
import hashlib
import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import arabic
import expansion
from prepare import here, root

from .attempts import complete, dispatch
from .limits import REFERENCES
from .pt_worker import stage_worker
from .reuse import lookup, profiles
from .stage2b import SCHEMA


def run(path, mode, upto):
    if mode not in ("qwen", "ar") or upto < 2:
        raise ValueError("Select a model and at least one prose step")
    raw_summary = (path / "summary.json").read_bytes()
    if hashlib.sha256(raw_summary).hexdigest() != path.name:
        raise ValueError("Stage 2A digest mismatch")
    info = json.loads(raw_summary)
    for name in (
        "worker.py",
        "silma_worker.py",
        "arabic_policy.py",
        "fleet.py",
        "pipeline_v2/limits.py",
    ):
        if (
            info["policy"][name]
            != hashlib.sha256((here / name).read_bytes()).hexdigest()
        ):
            raise ValueError("Rerun Stage 2A after worker changes")
    content = (path / "benchmark.jsonl").read_bytes()
    if (
        info["stage"] != "2A"
        or hashlib.sha256(content).hexdigest() != info["files"]["benchmark.jsonl"]
    ):
        raise ValueError("Benchmark drift")
    # One-character labels are not representative prose. Never leapfrog
    # a review-only rung to reach a later prompt in the same language.
    all_plans = list(map(json.loads, content.splitlines()))
    guards = {}
    for x in all_plans:
        if x["review_only"]:
            guards.setdefault(x["language"], x["step"])
    plans = [
        p
        for p in all_plans
        if (p["language"] == "ar") == (mode == "ar")
        and 2 <= p["step"] <= upto
        and p["step"] < guards.get(p["language"], upto + 1)
    ]
    plans.sort(key=lambda p: (p["step"], p["language"]))
    home = root / "outputs/pronunciation-v2/rehearsal" / path.name / mode
    run_plans(home, plans, mode, info)


def run_plans(home, plans, mode, info, control=None, *, independent=False):
    # Catalog probes are unrelated. Length ladders must still stop on failure.
    if independent and not all(p.get("review_only") for p in plans):
        raise ValueError("Independent probes must be review-only")
    home.mkdir(parents=True, exist_ok=True)
    refs = {}
    speakers = {}
    for lang in sorted({p["language"] for p in plans}):
        speakers[lang] = profiles(lang)
        refs.update(arabic.references() if lang == "ar" else expansion.references(lang))
    with closing(sqlite3.connect(home / "trial.db")) as db:
        if not db.execute(
            "select 1 from sqlite_master where name='request'"
        ).fetchone():
            db.executescript(SCHEMA)
            db.execute(
                "create table sample(id integer primary key,lang text,step integer,voice text,unique(lang,step,voice))"
            )
        with db:
            for p in plans:
                lang = p["language"]
                if (
                    p["allow_split"]
                    or p["batch_size"] != 1
                    or not all(b[1]["fits"] for b in p["budgets"].values())
                ):
                    raise ValueError("Unsafe probe")
                for v, profile in speakers[lang].items():
                    k = lookup(lang, v, profile, "passage", p)
                    db.execute(
                        "insert or ignore into request(lookup,lang,voice,kind,prompt,target,alternate,state) values(?,?,?,'passage',?,?,?,'candidate')",
                        (k, lang, v, p["spoken"], p["target"], p["alternate"]),
                    )
                    (i,) = db.execute(
                        "select id from request where lookup=?", (k,)
                    ).fetchone()
                    existing = db.execute(
                        "select id from sample where lang=? and step=? and voice=?",
                        (lang, p["step"], v),
                    ).fetchone()
                    if existing and existing != (i,):
                        raise ValueError("Changed rehearsal profile")
                    db.execute(
                        "insert or ignore into sample values(?,?,?,?)",
                        (i, lang, p["step"], v),
                    )

        def next_job():
            for p in plans:
                lang = p["language"]
                if (
                    not independent
                    and db.execute(
                        "select 1 from sample join request using(id) where sample.lang=? and step<? and state!='review'",
                        (lang, p["step"]),
                    ).fetchone()
                ):
                    continue
                for i, state in db.execute(
                    "select id,state from sample join request using(id) where sample.lang=? and step=? order by id",
                    (lang, p["step"]),
                ):
                    if state in ("leased", "candidate", "retry"):
                        return dispatch(db, i)
            return {"stop": True}

        first = next_job()
        if first.get("stop"):
            return
        # Always warm up with short prose, even when resuming a long trial.
        control = control or plans[0]
        voice = next(iter(speakers[control["language"]]))
        warm = {
            "id": "control",
            "kind": "passage",
            "items": [[voice, "warm", voice, control["spoken"]]],
            "seed": 14713,
        }
        render_jobs(db, home, mode, info, refs, warm, next_job)


def render_jobs(db, home, mode, info, refs, warm, next_job):
    files = ["worker.py", "arabic_policy.py", "silma_worker.py"]
    actual = subprocess.check_output(
        [
            "ssh",
            "pc",
            'wsl.exe bash -lc "cd ~/work/babel-v2-3a && sha256sum '
            + " ".join(files)
            + '"',
        ],
        text=True,
    )
    if [x.split()[0] for x in actual.splitlines()] != [
        info["policy"][f] for f in files
    ]:
        raise ValueError("Remote worker drift")
    cmd = f'wsl.exe bash -lc "cd ~/work/babel-v2-3a && PYTHONPATH=deps:. ../audio-first-a2/env/bin/python -u gpu_stdio.py {mode}"'
    if mode == "qwen":
        cmd, _ = stage_worker()
    with subprocess.Popen(
        ["ssh", "-T", "pc", cmd],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as pc:
        metrics = {}
        verified = set()
        try:
            for line in pc.stdout:
                route, data = json.loads(line)
                response = {}
                if route == "input":
                    response = {"refs": refs, "batches": [warm]}
                elif route == "reference":
                    if (data["frames"], data["prefix"]) != REFERENCES[data["voice"]]:
                        raise ValueError("SILMA reference drift")
                    verified.add(data["voice"])
                elif route == "next":
                    if mode == "ar" and verified != set(REFERENCES):
                        raise ValueError("Missing SILMA reference check")
                    job = next_job()
                    response = job
                elif route == "event":
                    if data["event"] == "loading":
                        (home / "device.json").write_text(json.dumps(data))
                    if data["event"] == "batch":
                        metrics = data
                    if data["event"] in ("oom", "unsupported"):
                        raise RuntimeError(data["event"])
                elif route == "audio":
                    ((voice, jid, encoded),) = data["clips"]
                    if [voice, jid] != job["items"][0][:2] or data["test"] != job["id"]:
                        raise ValueError("Incorrect clip")
                    raw = base64.b64decode(encoded, validate=True)
                    (home / (job["id"] + ".wav")).write_bytes(raw)
                    state = complete(db, home / "masters", job, metrics, raw)
                    print(voice, jid, state, flush=True)
                pc.stdin.write(json.dumps(response) + "\n")
                pc.stdin.flush()
        finally:
            pc.stdin.close()
        if pc.wait() != 0:
            raise RuntimeError("GPU process failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("mode", choices=["qwen", "ar"])
    parser.add_argument("--upto", type=int, default=3)
    args = parser.parse_args()
    run(args.snapshot.resolve(), args.mode, args.upto)
