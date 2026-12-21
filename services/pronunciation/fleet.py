"""Single writer. One transaction per request, including receipt validation."""

import base64
import io
import json
import os
import secrets
import shutil
import sqlite3
import time

import numpy as np
import soundfile as sf

from prepare import digest, pilot
from spoken import prompt


def probes(source):
    jobs = []
    for r in range(2):
        for j, i in enumerate((16, 48)):
            jobs.append(
                dict(id=f"p{r}{j}", kind="passage", items=source["0"]["B"][i : i + 16])
            )
        jobs.append(dict(id=f"w{r}", kind="word", items=source["0"]["W"][24:]))
    return jobs


def checked(raw, kind, text):
    with sf.SoundFile(io.BytesIO(raw)) as f:
        if (f.format, f.subtype, f.samplerate, f.channels) != (
            "WAV",
            "PCM_16",
            24000,
            1,
        ) or not 0 < len(f) <= 24000 * 48:
            raise ValueError("format")
        x = f.read(dtype="int16")
        if len(x) != len(f):
            raise ValueError("short upload")
    duration = len(x) / 24000
    if (np.abs(x.astype("int32")) > 196).sum() < 2040:
        return "silence", None, duration
    if duration < max(0.18, sum(c.isalnum() for c in text) / 40):
        return "truncated", None, duration
    if kind == "word" and duration > 2.8:
        return "long word", None, duration
    if (np.abs(x.astype("int32")) >= 32766).mean() > 0.01:
        return "clipping", None, duration
    buf = io.BytesIO()
    sf.write(buf, x, 24000, format="FLAC", subtype="PCM_16")
    return "", buf.getvalue(), duration


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".part")
    with temp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def clip(root, key):
    return root / key[:2] / key[2:4] / (key + ".flac")


def verify(db, store):
    for jid, key in db.execute("select id,sha from jobs where state='accepted'"):
        f = clip(store, key)
        if not f.exists() or digest(f.read_bytes()) != key:
            db.execute(
                "update jobs set state='pending',reason='missing or damaged',sha=null,bytes=null,seconds=null where id=?",
                (jid,),
            )
    db.commit()


def ranking(row):
    # Audio First workload. Compare seconds per unit of work at the same hourly rate.
    return 38562186 / row["passrate"] + 425224 / row["wordrate"]


class Fleet:
    def __init__(self, folder, store, slots=2, minimum=80):
        self.folder = folder
        self.store = store
        self.slots = slots
        self.minimum = minimum
        self.db = sqlite3.connect(
            folder / "queue.db", timeout=30, check_same_thread=False
        )
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma journal_mode=WAL")
        self.db.execute("pragma synchronous=FULL")
        self.source = json.loads((pilot / "optimize/abc/private/input").read_text())
        self.tests = {x["id"]: x for x in probes(self.source)}
        self.last_probe = {}

    def register(self, name, token):
        with self.db:
            self.db.execute(
                "insert into workers(id,token,stage,started,seen) values(?,?,'launch',?,?)",
                (name, digest(token.encode()), time.time(), time.time()),
            )

    def expire(self, now):
        self.db.execute(
            """update jobs set state='pending',lease=null where lease in
   (select id from leases where expires<=?)""",
            (now,),
        )
        self.db.execute("delete from leases where expires<=?", (now,))

    def retire(self, name):
        self.db.execute("update workers set stage='retired' where id=?", (name,))
        self.db.execute("update leases set expires=0 where worker=?", (name,))

    def tick(self, now):
        self.expire(now)
        workers = list(self.db.execute("select * from workers where stage!='retired'"))
        for r in workers:
            if now - r["seen"] > (1800 if r["stage"] in ("launch", "loading") else 720):
                self.retire(r["id"])
        # Re-rank on every arrival, including late starts and requalifications.
        # Active workers win ties. A displaced worker finishes its current upload
        # before its slot becomes available, and cannot lease another batch.
        pool = sorted(
            self.db.execute(
                "select * from workers where stage in ('qualified','active') "
                "order by stage,id"
            ),
            key=ranking,
        )
        busy = {r[0] for r in self.db.execute("select worker from leases")}
        draining = 0
        for name in [r[0] for r in self.db.execute(
            "select id from workers where stage='draining'"
        )] + [r["id"] for r in pool[self.slots:]]:
            if name in busy:
                self.db.execute("update workers set stage='draining' where id=?", (name,))
                draining += 1
            else:
                self.retire(name)
        winners = pool[:self.slots]
        free = self.slots - draining - sum(r["stage"] == "active" for r in winners)
        for r in winners:
            if free > 0 and r["stage"] == "qualified":
                self.db.execute("update workers set stage='active' where id=?", (r["id"],))
                free -= 1

    def lease(self, r):
        db = self.db
        old = db.execute(
            "select batch from leases where worker=? and session=? and expires>?",
            (r["id"], r["session"], time.time()),
        ).fetchone()
        if old:
            return json.loads(old[0])
        if self.folder.joinpath("STOP").exists():
            return {"stop": True}
        if shutil.disk_usage(self.store).free < 2 * 1024**3:
            self.folder.joinpath("STOP").touch()
            return {"stop": True}
        first = db.execute(
            "select attempt,kind from jobs where state='pending' order by attempt desc limit 1"
        ).fetchone()
        if not first:
            return {"wait": 10}
        attempt, kind = first
        limit = 1 if attempt else (16 if kind == "passage" else 24)
        rows = db.execute(
            """select j.id,j.voice,u.text,u.lang from jobs j join units u on j.unit=u.id
    where state='pending' and attempt=? and j.kind=? order by j.size,j.id limit ?""",
            (attempt, kind, limit),
        ).fetchall()
        key = secrets.token_hex(16)
        items = []
        for jid, v, t, lang in rows:
            t = prompt(lang, kind, t, v, attempt)
            ref = v + "w" if kind == "word" and v + "w" in self.source["refs"] else v
            items.append([v, str(jid), ref, t + ("." if ref != v and not t.endswith((".", "!")) else "")])
            db.execute("update jobs set state='leased',lease=? where id=?", (key, jid))
        job = dict(
            id=key,
            kind=kind,
            items=items,
            split=attempt == 2 and kind == "passage",
            seed=14713 + int(rows[0][0]) + attempt * 1000003,
        )
        db.execute(
            "insert into leases values(?,?,?,?,?,null)",
            (key, r["id"], r["session"], time.time() + 720, json.dumps(job)),
        )
        return job

    def retry(self, jid, reason):
        self.db.execute(
            """update jobs set attempt=attempt+1,reason=?,lease=null,
   state=case when attempt>=2 then 'quarantine' else 'pending' end where id=?""",
            (reason, jid),
        )

    def receive(self, job, metrics, clips):
        items = {i[1]: i for i in job["items"]}
        for voice, jid, encoded in clips:
            v, _, _, text = items[jid]
            if v != voice:
                raise ValueError("voice")
            if not self.db.execute(
                "select 1 from jobs where id=? and lease=?", (jid, job["id"])
            ).fetchone():
                continue
            flagged = metrics["bad"][list(items).index(jid)]
            reason, audio, seconds = checked(
                base64.b64decode(encoded, validate=True), job["kind"], text
            )
            if flagged or reason:
                # The pinned worker only emits a boolean. Record independent
                # PCM findings without guessing which model-side guard fired.
                detail = reason or "worker flag only"
                if flagged:
                    detail = f"worker flag ({detail}, {seconds:.3f}s)"
                self.db.execute(
                    "create table if not exists failures(job integer, attempt integer, "
                    "reason text, seconds real, worker text, seed integer)"
                )
                self.db.execute(
                    "insert into failures select j.id,j.attempt+1,?,?,l.worker,? "
                    "from jobs j join leases l on l.id=j.lease where j.id=?",
                    (detail, seconds, job["seed"], jid),
                )
                self.retry(jid, detail)
                continue
            key = digest(audio)
            save(clip(self.store, key), audio)
            self.db.execute(
                "update jobs set state='accepted',lease=null,sha=?,bytes=?,seconds=? where id=?",
                (key, len(audio), seconds, jid),
            )

    def probe(self, r, event):
        label = event["test"]
        test = self.tests[label]
        if event["keys"] != [x[:2] for x in test["items"]] or len(event["bad"]) != len(
            test["items"]
        ):
            raise ValueError("probe mismatch")
        sec = float(event["seconds"])
        if not 0 < sec < 720:
            raise ValueError("timing")
        data = json.loads(r["probes"])
        data[label] = [sec, sum(event["bad"]), event.get("gpu_stats", {})]
        self.db.execute(
            "update workers set probes=?,stage='testing' where id=?",
            (json.dumps(data), r["id"]),
        )
        if len(data) != len(self.tests):
            return

        def rate(prefix):
            ids = [k for k in self.tests if k.startswith(prefix)]
            return sum(
                len(item[3]) if prefix == "p" else 1
                for k in ids
                for item in self.tests[k]["items"]
            ) / sum(data[k][0] for k in ids)

        self.last_probe[r["id"]] = time.monotonic()
        p, w = rate("p"), rate("w")
        ok = (
            p >= max(self.minimum, 0.80 * (r["passrate"] or 0))
            and w >= 2
            and not any(d[1] for d in data.values())
        )
        self.db.execute(
            "update workers set stage=?,passrate=?,wordrate=?,slow=0 where id=?",
            ("qualified" if ok else "retired", p, w, r["id"]),
        )

    def handle(self, name, token, session, route, x):
        db = self.db
        r = db.execute("select * from workers where id=?", (name,)).fetchone()
        if not r or not secrets.compare_digest(digest(token.encode()), r["token"]):
            raise PermissionError()
        if r["stage"] == "retired" or (self.folder / "STOP").exists():
            return {"stop": True}
        evt = x.get("event") if route == "event" else None
        if evt == "start" and r["session"] != session:
            db.execute("update leases set expires=0 where worker=?", (name,))
            self.expire(time.time())
            db.execute(
                "update workers set session=?,stage='loading',seen=?,probes='{}',passrate=null,wordrate=null where id=?",
                (session, time.time(), name),
            )
            return {}
        if not session or session != r["session"]:
            raise PermissionError()
        db.execute("update workers set seen=? where id=?", (time.time(), name))
        if route == "input":
            return dict(refs=self.source["refs"], batches=list(self.tests.values()))
        if route == "next":
            if r["stage"] == "recheck":
                db.execute(
                    "update workers set probes='{}',stage='testing' where id=?", (name,)
                )
                return {"recheck": True}
            return self.lease(r) if r["stage"] == "active" else {"wait": 5}
        if evt in ("error", "done"):
            self.retire(name)
            return {}
        label = x.get("test")
        if label in self.tests:
            if evt == "batch" and r["stage"] in ("loading", "testing"):
                self.probe(r, x)
            if evt in ("oom", "unsupported"):
                self.retire(name)
            return {}
        if evt in ("start", "loading", "ready", "warmup", "begin"):
            return {}
        lease = db.execute(
            "select * from leases where id=? and worker=? and session=? and expires>?",
            (label, name, session, time.time()),
        ).fetchone()
        if not lease:
            return {}
        job = json.loads(lease["batch"])
        if evt == "batch":
            if (
                x["keys"] != [i[:2] for i in job["items"]]
                or len(x["bad"]) != len(job["items"])
                or not 0 < x["seconds"] < 720
            ):
                raise ValueError("metrics")
            db.execute("update leases set metrics=? where id=?", (json.dumps(x), label))
        elif route == "audio":
            self.receive(job, json.loads(lease["metrics"]), x["clips"])
        elif evt in ("uploaded", "oom", "unsupported"):
            for row in db.execute(
                "select id from jobs where lease=?", (label,)
            ).fetchall():
                self.retry(row[0], evt + " missing")
            db.execute("delete from leases where id=?", (label,))
            if evt == "uploaded":
                db.execute(
                    "insert into meta values('batches','1') on conflict(key) do update set value=cast(value as integer)+1"
                )
            if r["stage"] == "draining":
                self.retire(name)
            elif evt == "uploaded" and len(job["items"]) >= 16:
                seconds = json.loads(lease["metrics"])["seconds"]
                ratio = (
                    sum(len(i[3]) for i in job["items"]) / r["passrate"]
                    if job["kind"] == "passage"
                    else len(job["items"]) / r["wordrate"]
                ) / seconds
                # Short headings have fixed decoding overhead. Only compare
                # representative batches, with a cooldown after each probe.
                comparable = (
                    job["kind"] == "word"
                    or sum(len(i[3]) for i in job["items"]) >= 16 * 80
                )
                cooled = time.monotonic() - self.last_probe.get(name, 0) >= 1800
                slow = r["slow"] + 1 if comparable and cooled and ratio < 0.65 else 0
                db.execute(
                    "update workers set slow=?,stage=? where id=?",
                    (slow, "recheck" if slow >= 4 else "active", name),
                )
        return {}
