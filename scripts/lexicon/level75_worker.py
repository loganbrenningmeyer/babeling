"""Resume the authorized level75 run only. Never publish or run recovery."""

import fcntl
import json
import sqlite3
import sys
import time
from .level75 import ROOT
from . import enrich_run as run, enrich as e, verification
from babeling_nlp.luna_translation import client


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj))
    temp.replace(path)


def process(db, folder, *, root=None):
    root = ROOT if root is None else root
    manifest = json.loads((folder / "manifest.json").read_text())
    if manifest["digest"] != db.execute("SELECT digest FROM meta").fetchone()[0]:
        raise ValueError("Wrong run")
    waiting = []
    active = 0
    for name, count, n, digest in manifest["shards"]:
        p = folder / name
        marker = p / "batch.id"
        if (p / "imported").exists():
            continue
        if not marker.exists():
            waiting.append((p, digest))
            continue
        uid = marker.read_text().strip()
        if not uid:
            raise ValueError(f"Reconcile ambiguous upload at {p}")
        b = client().batches.retrieve(uid)
        c = b.request_counts
        save(
            p / "status.json",
            dict(
                status=b.status,
                completed=c.completed if c else 0,
                failed=c.failed if c else 0,
                updated=time.time(),
            ),
        )
        if b.status in ("cancelled", "failed"):
            (p / "failure.txt").write_text(str(b.errors))
            raise ValueError(f"Inspect {p}/failure.txt before resuming")
        if b.status not in ("completed", "expired"):
            active += 1
            continue
        for kind, file_id in [
            ("errors", b.error_file_id),
            ("results", b.output_file_id),
        ]:
            if file_id:
                (p / (kind + ".jsonl")).write_text(client().files.content(file_id).text)
        if b.output_file_id:
            e.ingest(db, p, p / "results.jsonl")
        (p / "imported").touch()
        print("Imported", p, flush=True)
    if (root / "PAUSE").exists():
        return False
    for p, digest in waiting[: max(0, 6 - active)]:
        if (root / "PAUSE").exists():
            break
        if e.checksum(p / "requests.jsonl") != digest:
            raise ValueError("Changed requests")
        print("Submitting", p, flush=True)
        e.remote(p, True)
    return not waiting and not active


def remaining(db, stage):
    if stage == "draft":
        return db.execute(
            "select expected - (select count(*) from draft) from run_config"
        ).fetchone()[0]
    op = "IS NULL" if stage == "strict" else "='OK'"
    return db.execute(f"""select count(*) from draft d left join audit a
        on a.id=+d.id and a.target=+d.target and a.stage='strict'
        where d.verdict is null and a.code {op}""").fetchone()[0]


def main():
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Explicit --live required")
    lock = (ROOT / "worker.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if (ROOT / "verified").read_text() != "807940":
        raise ValueError("Wrong plan")
    db = sqlite3.connect(ROOT / "run.sqlite", timeout=60)
    db.execute("PRAGMA journal_mode=WAL")
    drive(db, ROOT)


def drive(db, root):
    for stage in run.STAGES:
        for attempt in range(3):
            folder = root / (stage if not attempt else f"{stage}-retry{attempt}")
            if not folder.exists():
                left = remaining(db, stage)
                if not left:
                    break
                if attempt and left > 10000:
                    raise ValueError("Too many missing slots for automatic retry")
                run.export(db, folder, stage)
            while True:
                save(root / "heartbeat.json", dict(wave=folder.name, time=time.time()))
                try:
                    if process(db, folder, root=root):
                        break
                except Exception as exc:
                    if type(exc).__name__ not in (
                        "APIConnectionError",
                        "APITimeoutError",
                        "RateLimitError",
                        "InternalServerError",
                    ):
                        raise
                    print("Transient error", type(exc).__name__, flush=True)
                time.sleep(90)
        if remaining(db, stage):
            raise ValueError("Unresolved requests")
        if stage == "strict" and (root / "HOLD_AFTER_STRICT").exists():
            print("Strict review complete; holding before contrast", flush=True)
            return
    verification.complete(db)
    (root / "finished").touch()
    print("Complete; no publication", flush=True)


if __name__ == "__main__":
    main()
