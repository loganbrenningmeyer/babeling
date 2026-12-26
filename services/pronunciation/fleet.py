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

from prepare import default, digest, pilot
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


def checked(raw, kind, text, *, japanese=False, silma=False):
    from worker import japanese_word_limit, word_limit
    maximum = 58 if japanese and kind=="passage" else 48
    with sf.SoundFile(io.BytesIO(raw)) as f:
        if (f.format, f.subtype, f.samplerate, f.channels) != (
            "WAV",
            "PCM_16",
            24000,
            1,
        ) or not 0 < len(f) <= 24000 * maximum:
            raise ValueError("format")
        x = f.read(dtype="int16")
        if len(x) != len(f):
            raise ValueError("short upload")
    duration = len(x) / 24000
    if (np.abs(x.astype("int32")) > 196).sum() < 2040:
        return "silence", None, duration
    if duration < max(0.18, sum(c.isalnum() for c in text) / 40):
        return "truncated", None, duration
    if kind == "word" and duration > (japanese_word_limit(text) if japanese else 2.8 if silma else word_limit(text)):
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
    word_floor = 2  # speed-test words per second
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
        self.arabic = bool(self.db.execute(
            "select 1 from meta where key='engine' and value='silma-v1'"
        ).fetchone())
        self.sentence = bool(self.db.execute(
            "select 1 from meta where key='scope' and value='sentence-v1'"
        ).fetchone())
        self.expansion = None
        if self.db.execute("select 1 from meta where key='engine' and value='qwen-expansion-v1'").fetchone():
            from expansion import probes as expansion_probes
            self.expansion = self.db.execute("select value from meta where key='lang'").fetchone()[0]
            self.source, self.tests = expansion_probes(self.db, self.expansion)
            self.minimum = 30 if self.expansion in ("ko","ja") else 65
            chars, words = self.db.execute(
                "select sum(case when kind='passage' then size else 0 end),sum(kind='word') from jobs"
            ).fetchone()
            self.rank = lambda row: chars / row["passrate"] + words / row["wordrate"]
        elif self.arabic:
            from arabic import probes as arabic_probes
            self.source, self.tests = arabic_probes(self.db)
            forms = self.db.execute("select value from meta where key='numeric_forms'").fetchone()
            self.numeric_forms = json.loads(forms[0]) if forms else {}
            self.minimum = 30
            chars, words = self.db.execute(
                "select sum(case when kind='passage' then size else 0 end),sum(kind='word') from jobs"
            ).fetchone()
            self.rank = lambda row: chars / row["passrate"] + words / row["wordrate"]
        else:
            self.rank = ranking
            self.source = json.loads((pilot / "optimize/abc/private/input").read_text())
            self.tests = {x["id"]: x for x in probes(self.source)}
        self.last_probe = {}
        self.scaler = None
        self.received_at = None

    def register(self, name, token):
        with self.db:
            self.insert_worker(name, token)

    def insert_worker(self, name, token):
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
        expired = self.db.execute("delete from leases where expires<=?", (now,))
        if self.scaler:
            self.scaler.expired += expired.rowcount

    def retire(self, name):
        self.db.execute("update workers set stage='retired' where id=?", (name,))
        self.db.execute("update leases set expires=0 where worker=?", (name,))

    def tick(self, now):
        self.expire(now)
        workers = list(self.db.execute("select * from workers where stage!='retired'"))
        for r in workers:
            if self.scaler and r["stage"] == "launch" and r["id"] in self.scaler.pulls:
                reason = self.scaler.pulls[r["id"]].timeout(now-r["seen"], now)
                if reason:
                    print("Retiring", r["id"], reason)
                    self.retire(r["id"])
                continue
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
            key=self.rank,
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
        if shutil.disk_usage(self.store).free < (12 if self.expansion or self.sentence or self.folder.resolve() == default.resolve() else 2) * 1024**3:
            self.folder.joinpath("STOP").touch()
            return {"stop": True}
        first = db.execute(
            "select attempt,kind from jobs where state='pending' order by attempt desc limit 1"
        ).fetchone()
        if not first:
            return {"wait": 10}
        attempt, kind = first
        limit = 1 if attempt else (7 if self.sentence else 16 if kind == "passage" else 24)
        rows = db.execute(
            """select j.id,j.voice,u.text,u.lang from jobs j join units u on j.unit=u.id
    where state='pending' and attempt=? and j.kind=? order by j.size,j.id limit ?""",
            (attempt, kind, limit),
        ).fetchall()
        if self.expansion == "ja":
            rows = db.execute(
                """select j.id,j.voice,u.text,u.lang from jobs j join units u on j.unit=u.id
                where state='pending' and attempt=? and j.kind=? and j.voice=?
                order by j.size,j.id limit ?""",
                (attempt,kind,rows[0][1],1 if attempt else 12),
            ).fetchall()
        if self.arabic:
            # Keep one narrator per lease and batch retries by attempt.
            rows = db.execute(
                """select j.id,j.voice,u.text,u.lang from jobs j join units u on j.unit=u.id
                where state='pending' and attempt=? and j.kind=? and j.voice=?
                order by j.size,j.id limit ?""",
                (attempt, kind, rows[0][1], 24 if kind == "word" else 8),
            ).fetchall()
        key = secrets.token_hex(16)
        items = []
        for jid, v, t, lang in rows:
            if self.expansion=="ja" and attempt:
                t=db.execute("select alternate from japanese q join jobs j on j.unit=q.unit where j.id=?",(jid,)).fetchone()[0]
            if self.arabic and any(c.isdigit() for c in t):
                t = self.numeric_forms[kind + "|" + t]
            if not self.arabic and not self.sentence and not self.expansion:
                t = prompt(lang, kind, t, v, attempt)
            # The paired 1.7B trial used the word reference for this narrator
            # with the original passage punctuation and unchanged voice key.
            ref = v
            if kind == "passage" and v == "esESm12-v1":
                ref = v + "w"
                if ref not in self.source["refs"]:
                    raise ValueError("Missing short Spanish reference")
            elif kind == "word" and v + "w" in self.source["refs"]:
                ref = v + "w"
                if not t.endswith((".", "!")):
                    t += "."
            items.append([v, str(jid), ref, t])
            db.execute("update jobs set state='leased',lease=? where id=?", (key, jid))
        job = dict(
            id=key,
            kind=kind,
            items=items,
            split=not self.sentence and attempt == 2 and kind == "passage",
            seed=14713 + int(rows[0][0]) + attempt * 1000003,
        )
        if self.arabic:
            job["attempt"] = attempt
        db.execute(
            "insert into leases values(?,?,?,?,?,null)",
            (key, r["id"], r["session"], time.time() + 720, json.dumps(job)),
        )
        return job

    def retry(self, jid, reason):
        self.db.execute(
            """update jobs set attempt=attempt+1,reason=?,lease=null,
   state=case when attempt>=? then 'quarantine' else 'pending' end where id=?""",
            (reason, 1 if self.expansion=="ja" else 2, jid),
        )

    def receive(self, job, metrics, clips):
        items = {i[1]: i for i in job["items"]}
        accepted = rejected = 0
        for voice, jid, encoded in clips:
            v, _, _, text = items[jid]
            if v != voice:
                raise ValueError("voice")
            row = self.db.execute(
                "select size from jobs where id=? and lease=?", (jid, job["id"])
            ).fetchone()
            if not row:
                continue
            flagged = metrics["bad"][list(items).index(jid)]
            raw = base64.b64decode(encoded, validate=True)
            reason, audio, seconds = checked(
                raw, job["kind"], text, japanese=self.expansion=="ja", silma=self.arabic
            )
            if self.expansion=="ja":
                from worker import japanese_cap
                cap=japanese_cap(job["kind"]=="word",[i[3] for i in job["items"]])
                if seconds>=cap/12.5-0.15:
                    reason="near token limit"
            if self.sentence:
                # The rehearsed image reports options and marks cap hits as bad.
                # Independently reject near-limit audio before recording a receipt.
                cap = min(575, round(95 + 1.55 * max(len(i[3]) for i in job["items"])))
                if seconds >= cap / 12.5 - 0.15:
                    reason = "near token limit"
            if self.arabic and not reason:
                from arabic_policy import endpoint
                wave, _ = sf.read(io.BytesIO(audio), dtype="float32")
                if endpoint(wave):
                    reason = "strong endpoint"
            if flagged or reason:
                if self.expansion == "ja":
                    save(self.folder / "quarantine" / f"{int(jid)}-{job['seed']}.wav", raw)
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
                rejected += 1
                self.retry(jid, detail)
                continue
            accepted += row[0]
            key = digest(audio)
            save(clip(self.store, key), audio)
            if self.sentence:
                self.db.execute(
                    """insert or replace into takes
                    select id,?,attempt,?,?,? from jobs where id=?""",
                    (job["seed"], items[jid][2], job["id"], key, jid),
                )
            self.db.execute(
                "update jobs set state='accepted',lease=null,sha=?,bytes=?,seconds=? where id=?",
                (key, len(audio), seconds, jid),
            )

        return accepted, rejected

    def probe_plan(self, row):
        if self.db.execute(
            "select 1 from meta where key=? and value=?",
            ("short-plan:" + row["id"], row["session"]),
        ).fetchone():
            return {k: self.tests[k] for k in ("p00", "p01", "w0")}
        return self.tests

    def reject_speed(self, row, label):
        if self.sentence:
            self.db.execute("insert or replace into meta values(?,?)",
                            ("speed-rejected:"+row["id"], label))
        print("Speed rejection", row["id"], label)
        self.retire(row["id"])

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
        plan = self.probe_plan(r)
        floor = self.minimum
        retry = False
        if self.sentence and self.scaler:
            active = self.db.execute("select count(*) from workers where stage='active'").fetchone()[0]
            if active < self.slots:
                floor = 65
                retry = active < self.slots / 2 and not r["passrate"] and not self.db.execute(
                    "select 1 from meta where key=? and value=?",
                    ("speed-retest:"+r["id"],r["session"])).fetchone()
        if self.scaler or self.expansion=="ja":
            # Even infinitely fast remaining probes cannot recover this score.
            for prefix, minimum in (
                ("p", max(50 if retry else floor, 0.8 * (r["passrate"] or 0))),
                ("w", self.word_floor),
            ):
                ids = [k for k in plan if k.startswith(prefix)]
                units = sum(
                    len(item[3]) if prefix == "p" else 1
                    for k in ids
                    for item in plan[k]["items"]
                )
                elapsed = sum(data[k][0] for k in ids if k in data)
                if not any(event["bad"]) and elapsed * minimum > units:
                    self.reject_speed(r,label)
                    return
                if any(event["bad"]):
                    print("Early probe rejection", r["id"], label)
                    self.retire(r["id"])
                    return
        if not plan.keys() <= data.keys():
            return

        def rate(prefix):
            ids = [k for k in plan if k.startswith(prefix)]
            return sum(
                len(item[3]) if prefix == "p" else 1
                for k in ids
                for item in self.tests[k]["items"]
            ) / sum(data[k][0] for k in ids)

        self.last_probe[r["id"]] = time.monotonic()
        p, w = rate("p"), rate("w")
        clean = not any(d[1] for d in data.values())
        if retry and 50 <= p < 65 and clean and w >= self.word_floor:
            self.db.execute("insert or replace into meta values(?,?)",
                            ("speed-retest:"+r["id"],r["session"]))
            self.db.execute("update workers set stage='recheck' where id=?", (r["id"],))
            print("Retesting borderline sentence worker",r["id"],round(p,1))
            return
        ok = p >= max(floor, 0.80 * (r["passrate"] or 0)) and w >= self.word_floor and clean
        if self.sentence and clean and not ok:
            self.reject_speed(r,label)
            return
        if self.sentence and ok and p<80:
            print("Provisional sentence worker",r["id"],round(p,1))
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
        if self.expansion and evt=="start" and name!="preflight":
            from prepare import here
            from worker import REVISIONS
            if (x.get("worker_sha256")!=digest((here/"worker.py").read_bytes())
                    or x.get("revision")!=REVISIONS["1.7B"] or x.get("backend")!="sdpa"):
                self.retire(name)
                return {"stop":True}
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
            # The pinned worker reuses its initial plan for later checks.
            # Leave inherited and already-testing sessions on their original plan.
            if (
                self.scaler
                and r["stage"] == "loading"
                and db.execute(
                    "select count(*) from workers where stage='active'"
                ).fetchone()[0]
                < self.slots
            ):
                db.execute(
                    "insert or replace into meta values(?,?)",
                    ("short-plan:" + name, session),
                )
            return dict(
                refs=self.source["refs"], batches=list(self.probe_plan(r).values())
            )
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
            if self.expansion=="ja":
                from worker import japanese_cap
                expected=japanese_cap(job["kind"]=="word",[i[3] for i in job["items"]])
                if (x.get("temperature")!=0.55 or x.get("token_limit")!=expected
                        or x.get("seed")!=job["seed"] or x.get("non_streaming") is not True):
                    raise ValueError("Japanese rendering profile mismatch")
            if self.sentence and (
                job["split"] or x.get("options", {}).get("split") is not False
                or x.get("seed") != job["seed"] or x.get("non_streaming") is not True
            ):
                raise ValueError("Missing continuous-take evidence")
            db.execute("update leases set metrics=? where id=?", (json.dumps(x), label))
        elif route == "audio":
            accepted, rejected = self.receive(
                job, json.loads(lease["metrics"]), x["clips"]
            )
            if self.scaler and (accepted or rejected):
                latency = time.monotonic() - self.received_at if self.received_at else 0
                self.scaler.record(name, accepted, rejected, latency, label, session)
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
            elif evt == "uploaded" and len(job["items"]) >= (7 if self.sentence else 12 if self.expansion=="ja" else 16):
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
                    or sum(len(i[3]) for i in job["items"]) >= (12 * 35 if self.expansion=="ja" else 16 * 80)
                )
                cooled = time.monotonic() - self.last_probe.get(name, 0) >= 1800
                slow = r["slow"] + 1 if comparable and cooled and ratio < 0.65 else 0
                db.execute(
                    "update workers set slow=?,stage=? where id=?",
                    (slow, "recheck" if slow >= 4 else "active", name),
                )
        return {}
