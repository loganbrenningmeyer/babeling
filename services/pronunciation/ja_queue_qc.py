"""Offline transcript screening of verified fleet FLACs. No cloud calls."""

import fcntl
import sqlite3
import subprocess
import sys
from contextlib import closing

from arabic import read, save
from expansion import OUT, check, identity, inputs, require
from fleet import clip
from ja_check import error, hit, norm, reasons, retry
from prepare import digest, here, root


def receipts(db, store):
    rows = list(
        db.execute("""select j.id,j.sha,j.seconds,j.attempt,j.kind,q.target,p.sha
    from jobs j join japanese q on j.unit=q.unit left join prior_ja p on j.id=p.job
    where j.state='accepted' order by j.id""")
    )
    require(
        len(rows) == db.execute("select count(*) from jobs").fetchone()[0],
        "Finish jobs and resolve waveform quarantines first",
    )
    for sha in {s for r in rows for s in (r[1], r[-1]) if s}:
        require(digest(clip(store, sha).read_bytes()) == sha, "Damaged master")
    return rows


def classify(row, models):
    jid, sha, secs, attempt, kind, target, prior = row
    line = kind == "passage"
    for m in models:
        require(m[sha]["sha"] == sha, "Stale transcript")
    s, a = [m[sha]["heard"] for m in models]
    n = len(norm(target))
    require(n > 0, "Missing phonetic reference")
    take = {
        "qc": "",
        "seconds": secs,
        "rate": n / secs,
        "screenRate": error(target, s, line) / n,
        "screenHit": line or hit(target, s, False),
        "ending": norm(target)[-3:] == norm(s)[-3:],
    }
    why = reasons(take, line)
    if error(target, a, line) / n > (0.23 if line else 0):
        why.append("audit disagreement")
    if not line and len(target) > 18:
        why.append("long kana expansion")
    if attempt:
        why.append("review regenerated audio")
    return {
        "id": jid,
        "sha": sha,
        "prior": prior,
        "target": target,
        "screen": s,
        "audit": a,
        "why": why,
        "retry": not attempt and retry(take, line),
    }


def verify_screen(db, folder, signature):
    report = read(folder / "screen.json")
    require(
        report["signature"] == signature
        and report["receipts"] == identity(receipts(db, folder.parent / "masters")),
        "Refresh Japanese screen",
    )
    return identity(report)


def requeue(db, report):
    with db:
        for rec in report["flags"]:
            if not rec["retry"]:
                continue
            jid = rec["id"]
            db.execute(
                "insert into prior_ja select id,sha,seconds,bytes from jobs where id=? and sha=? and state='accepted' and attempt=0",
                (jid, rec["sha"]),
            )
            changed = db.execute(
                """update jobs set state='pending',attempt=1,reason='Japanese screen',sha=null,bytes=null,seconds=null
             where id=? and sha=? and state='accepted' and attempt=0""",
                (jid, rec["sha"]),
            )
            require(changed.rowcount == 1, "Stale retry")


def restore(db, store, choices):
    """Restore only an explicitly chosen, verified first take after a retry."""
    with db:
        for jid, sha in choices.items():
            row = db.execute(
                "select sha,seconds,bytes from prior_ja where job=?", (int(jid),)
            ).fetchone()
            require(
                row and row[0] == sha and digest(clip(store, sha).read_bytes()) == sha,
                "Wrong original",
            )
            changed = db.execute(
                """update jobs set sha=?,seconds=?,bytes=?,state='accepted',reason='reviewed original'
                 where id=? and attempt>0 and state in ('accepted','quarantine')""",
                (*row, int(jid)),
            )
            require(changed.rowcount == 1, "Retry unfinished")


def main(action, scope):
    require(
        scope in ("full", "rehearsal") and action in ("screen", "retry", "restore"),
        "Invalid Japanese stage",
    )
    folder = OUT / "ja" / scope
    store = folder.parent / "masters"
    with (
        (folder / "controller.lock").open("a") as lock,
        closing(
            sqlite3.connect((folder / "queue.db").as_uri() + "?mode=rw", uri=True)
        ) as db,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        sig = inputs("ja")[-1]
        meta = check(db, "ja", scope, sig)
        require(
            meta["store"] == str(store)
            and not db.execute("select 1 from charges where stop is null").fetchone(),
            "Reconcile fleet first",
        )
        if action == "restore":
            choices = read(folder / "restore.json")
            require(choices["signature"] == sig, "Wrong snapshot")
            return restore(db, store, choices["originals"])
        rows = receipts(db, store)
        if action == "retry":
            verify_screen(db, folder, sig)
        else:
            save(folder / "flacs.json", sorted({r[1] for r in rows}))
            models = []
            for name in ("asr", "second"):
                subprocess.run(
                    [
                        root / "outputs/silma-pilot/.venv/bin/python",
                        here / "ja_asr.py",
                        name,
                        "--folder",
                        folder,
                        "--masters",
                        store,
                    ],
                    cwd=root,
                    check=True,
                )
                models.append(read(folder / (name + ".json")))
            flags = [c for row in rows if (c := classify(row, models))["why"]]
            save(
                folder / "screen.json",
                {"signature": sig, "receipts": identity(rows), "flags": flags},
            )
        report = read(folder / "screen.json")
        print(
            len(report["flags"]),
            "review flags,",
            sum(x["retry"] for x in report["flags"]),
            "retry candidates",
        )
        if action == "retry":
            requeue(db, report)


if __name__ == "__main__":
    main(*sys.argv[1:])
