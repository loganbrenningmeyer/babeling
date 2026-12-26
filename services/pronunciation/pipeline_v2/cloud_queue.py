"""Run a bound 4I queue on the existing SaladCloud scheduler.

One folder holds one language. It has the job, lease and worker tables the V1
controller already schedules, so V1 files stay untouched.
"""

import base64
import hashlib
import io
import json
import os
import secrets
import shutil
import sqlite3
import time
from contextlib import closing

import soundfile as sf

from fleet import Fleet, clip, save
from worker import japanese_cap, word_cap

from .attempts import inspect_audio
from .limits import PASSAGE_CAP
from .pt_worker import worker_source
from .reuse import key, profiles

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE units(id INTEGER PRIMARY KEY,lang TEXT,kind TEXT,text TEXT);
CREATE TABLE jobs(id INTEGER PRIMARY KEY,unit INTEGER,voice TEXT,kind TEXT,size INTEGER,
 state TEXT DEFAULT 'pending',attempt INTEGER DEFAULT 0,lease TEXT,reason TEXT,
 sha TEXT,bytes INTEGER,seconds REAL);
CREATE TABLE source(job INTEGER PRIMARY KEY,lookup TEXT,target TEXT,alternate TEXT);
CREATE TABLE takes(job INTEGER,attempt INTEGER,sha TEXT,seed INTEGER,lease TEXT,
 worker TEXT,prompt TEXT,frames INTEGER,PRIMARY KEY(job,attempt));
CREATE TABLE checks(job INTEGER,sha TEXT,verdict TEXT,gap INTEGER,heard TEXT,
 PRIMARY KEY(job,sha));
CREATE TABLE failures(job INTEGER,attempt INTEGER,reason TEXT,seconds REAL,worker TEXT,seed INTEGER);
CREATE TABLE workers(id TEXT PRIMARY KEY,token TEXT,session TEXT,stage TEXT,seen REAL,started REAL,
 passrate REAL,wordrate REAL,probes TEXT DEFAULT '{}',slow INTEGER DEFAULT 0);
CREATE TABLE leases(id TEXT PRIMARY KEY,worker TEXT,session TEXT,expires REAL,batch TEXT,metrics TEXT);
CREATE TABLE charges(id TEXT PRIMARY KEY,start REAL,stop REAL,rate REAL);
CREATE INDEX queue ON jobs(state,attempt,kind,size,id);
CREATE INDEX leased ON jobs(lease) WHERE lease IS NOT NULL;
"""
# Sentences the renderer may take unsupervised. Held and long ones wait.
RENDERABLE = "mode in ('direct','pieces') and binding is not null and not probe"
BATCH = {"qwen": {"word": 24, "passage": 16}, "silma": {"word": 24, "passage": 8}}
BATCH_CHARS = 2400


def engine(lang):
    return "silma" if lang == "ar" else "qwen"


def export(queue, lang, folder, sample=None):
    """Copy one language's dispatchable requests. A sample spreads over lengths."""
    if (folder / "queue.db").exists():
        raise FileExistsError("Never overwrite receipts. Use a new folder.")
    summary = json.loads((queue / "summary.json").read_text())
    if summary["stage"] != "4I" or not summary["panes"] or key(summary_info(summary)) != queue.name:
        raise ValueError("Expected a reader-bound 4I queue")
    voices = summary["profiles"][lang]
    if json.loads(json.dumps(profiles(lang))) != voices:
        raise ValueError("Narrator drift")
    with closing(sqlite3.connect((queue / "queue.db").as_uri() + "?mode=ro", uri=True)) as source:
        rows = source.execute(
            f"""select id,lookup,voice,kind,prompt,target,alternate from request
            where lang=? and state='candidate' and (kind='word' or id in
             (select m.request from member m join sentence s using(lang,location)
              where m.lang=? and {RENDERABLE}))
            order by kind,length(prompt),id""",
            (lang, lang),
        ).fetchall()
    if sample:
        kept = []
        for kind in ("word", "passage"):
            for voice in voices:
                pool = [r for r in rows if r[3] == kind and r[2] == voice]
                step = max(1, len(pool) // sample)
                kept += pool[::step][:sample]
        rows = kept
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / "building.db"
    temp.unlink(missing_ok=True)
    with closing(sqlite3.connect(temp)) as db, db:
        db.executescript(SCHEMA)
        for i, lookup, voice, kind, prompt, target, alternate in rows:
            db.execute("insert into units values(?,?,?,?)", (i, lang, kind, prompt))
            db.execute(
                "insert into jobs(id,unit,voice,kind,size) values(?,?,?,?,?)",
                (i, i, voice, kind, len(prompt)),
            )
            db.execute("insert into source values(?,?,?,?)", (i, lookup, target, alternate))
        db.executemany(
            "insert into meta values(?,?)",
            [("engine", "v2-" + engine(lang)), ("lang", lang), ("queue", queue.name),
             ("scope", "rehearsal" if sample else "full"),
             ("profiles", json.dumps(voices))],
        )
    temp.replace(folder / "queue.db")
    return len(rows)


def summary_info(summary):
    """The fields a 4I folder name hashes."""
    return {k: v for k, v in summary.items() if k != "counts"}


# Seconds of speech per letter or digit. Vowel marks are not letters, so vocalized
# Arabic is not counted twice. Measured on cloud rehearsal sentences: 250 for ar,
# 300 for each of the others.
AUDIO_PER_LETTER = {"ar": 0.145, "ja": 0.184, "ko": 0.209, "pt": 0.089}
# Seconds of audio a new GPU must produce per second, by voice model. Healthy Qwen
# GPUs measured about 3-4.5 and SILMA about 18. The floor only turns away broken
# or badly throttled GPUs: the scheduler already prefers faster ones.
AUDIO_FLOOR = {"qwen": 2.0, "silma": 8}
# Japanese speed-test words run slower than the shared 2 words/s; 1.2 matches its audio floor.
WORD_FLOOR = {"ja": 1.2}


def audio_per_char(lang, texts):
    """Expected seconds of speech per raw character of these prompts."""
    letters = sum(c.isalnum() for t in texts for c in t)
    return AUDIO_PER_LETTER[lang] * letters / sum(len(t) for t in texts)


class V2Fleet(Fleet):
    quick = None  # set by V2_QUICK_FLOOR for a quick rehearsal

    def __init__(self, folder, store, slots=2):
        self.folder, self.store, self.slots = folder, store, slots
        self.db = sqlite3.connect(folder / "queue.db", timeout=30, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma journal_mode=WAL")
        self.db.execute("pragma synchronous=FULL")
        meta = dict(self.db.execute("select * from meta"))
        if not meta.get("engine", "").startswith("v2-"):
            raise ValueError("Not a V2 queue")
        self.lang = meta["lang"]
        self.arabic = self.lang == "ar"
        self.sentence, self.expansion = False, None
        if self.arabic:
            from arabic import probes

            self.source, self.tests = probes(self.db)
        else:
            from expansion import probes

            self.source, self.tests = probes(self.db, self.lang)
        # The shared scheduler counts passage characters per second. Set each
        # language's floor so it means the same audio per GPU second everywhere.
        self.audio_per_char = audio_per_char(
            self.lang,
            [i[3] for t in self.tests.values() if t["kind"] == "passage" for i in t["items"]],
        )
        # A quick rehearsal may lower the floor and allow one flagged test word.
        self.quick = os.getenv("V2_QUICK_FLOOR")
        floor = float(self.quick or AUDIO_FLOOR[engine(self.lang)])
        self.minimum = floor / self.audio_per_char
        self.word_floor = WORD_FLOOR.get(self.lang, self.word_floor)
        with self.db:
            self.db.execute(
                "insert or replace into meta values('audio_per_char',?)", (str(self.audio_per_char),)
            )
        chars, words = self.db.execute(
            "select sum(case when kind='passage' then size else 0 end),sum(kind='word') from jobs"
        ).fetchone()
        self.rank = lambda row: chars / row["passrate"] + words / row["wordrate"]
        self.last_probe = {}
        self.scaler = None
        self.received_at = None

    def probe(self, r, event):
        """One flagged word in a Japanese or Portuguese speed-test batch is allowed.

        The probe seed is fixed, so a single word can fail on every GPU. Sentences
        must still be clean, and every real recording is checked on its own.
        """
        test = self.tests[event["test"]]
        bad = event.get("bad")
        if (
            (self.lang in ("ja", "pt") or self.quick) and test["kind"] == "word"
            and isinstance(bad, list) and len(bad) == len(test["items"]) and sum(bad) == 1
        ):
            word = test["items"][bad.index(True)]
            with self.db:
                self.db.execute(
                    "insert or replace into meta values(?,?)",
                    (f"probe-flag:{r['id']}:{event['test']}", f"{word[3]} ({word[0]})"),
                )
            print("Allowed one flagged probe word", word[3], word[0], r["id"])
            event = event | {"bad": [False] * len(bad)}
        return super().probe(r, event)

    def handle(self, name, token, session, route, x):
        if (
            route == "event" and x.get("event") == "start" and name != "preflight"
            and not self.arabic
            and x.get("worker_sha256") != hashlib.sha256(worker_source().encode()).hexdigest()
        ):
            # An image with the old limits must never receive V2 work.
            self.retire(name)
            return {"stop": True}
        return super().handle(name, token, session, route, x)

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
        if shutil.disk_usage(self.store).free < 12 * 1024**3:
            self.folder.joinpath("STOP").touch()
            return {"stop": True}
        # Words finish first. Adaptive scaling requires a passage-only queue.
        first = db.execute(
            "select attempt,kind,voice from jobs where state='pending' "
            "order by kind desc,attempt desc,size,id limit 1"
        ).fetchone()
        if not first:
            return {"wait": 10}
        attempt, kind, voice = first
        limit = 1 if attempt and kind == "passage" else BATCH[engine(self.lang)][kind]
        rows = db.execute(
            """select j.id,j.voice,u.text,s.alternate from jobs j join units u on j.unit=u.id
            join source s on s.job=j.id where state='pending' and attempt=? and j.kind=?
            and j.voice=? order by j.size,j.id limit ?""",
            (attempt, kind, voice, limit),
        ).fetchall()
        lease = secrets.token_hex(16)
        items, chars = [], 0
        for jid, v, text, alternate in rows:
            if self.lang == "ja" and attempt and alternate:
                text = alternate
            chars += len(text)
            if items and chars > BATCH_CHARS:
                break
            items.append([v, str(jid), v, text])
            db.execute("update jobs set state='leased',lease=? where id=?", (lease, jid))
        job = dict(
            id=lease, kind=kind, items=items, split=False, attempt=attempt,
            seed=(14713 + int(rows[0][0]) + attempt * 1000003) % 2147483647,
        )
        db.execute(
            "insert into leases values(?,?,?,?,?,null)",
            (lease, r["id"], r["session"], time.time() + 720, json.dumps(job)),
        )
        return job

    def token_limit(self, kind, texts):
        if kind == "passage":
            return PASSAGE_CAP
        return japanese_cap(True, texts) if self.lang == "ja" else word_cap(texts)

    def judge(self, job, metrics, item, flagged, raw):
        """Apply the V2 per-take checks to one item of a batch."""
        single = dict(job, items=[item])
        seen = {"bad": [bool(flagged)]}
        if not self.arabic:
            if (
                metrics.get("seed") != job["seed"]
                or metrics.get("non_streaming") is not True
                or metrics.get("options", {}).get("split") is not False
                or metrics.get("token_limit")
                != self.token_limit(job["kind"], [i[3] for i in job["items"]])
            ):
                raise ValueError("Rendering profile mismatch")
            seen |= dict(
                seed=job["seed"], options={"split": False}, batch=1,
                token_limit=self.token_limit(job["kind"], [item[3]]),
                temperature=metrics.get("temperature"),
            )
        return inspect_audio(self.lang, single, raw, seen)

    def receive(self, job, metrics, clips):
        order = [i[1] for i in job["items"]]
        items = {i[1]: i for i in job["items"]}
        accepted = rejected = 0
        for voice, jid, encoded in clips:
            if items[jid][0] != voice:
                raise ValueError("voice")
            row = self.db.execute(
                "select size,attempt from jobs where id=? and lease=?", (jid, job["id"])
            ).fetchone()
            if not row:
                continue
            raw = base64.b64decode(encoded, validate=True)
            reason, audio = self.judge(
                job, metrics, items[jid], metrics["bad"][order.index(jid)], raw
            )
            if reason:
                self.db.execute(
                    "insert into failures select id,attempt+1,?,null,(select worker from leases "
                    "where id=?),? from jobs where id=?",
                    (reason, job["id"], job["seed"], jid),
                )
                self.retry(jid, reason)
                rejected += 1
                continue
            sha = hashlib.sha256(audio).hexdigest()
            save(clip(self.store, sha), audio)
            with sf.SoundFile(io.BytesIO(audio)) as f:
                frames = len(f)
            self.db.execute(
                "insert or replace into takes select ?,?,?,?,?,worker,?,? from leases where id=?",
                (jid, row["attempt"], sha, job["seed"], job["id"], items[jid][3], frames, job["id"]),
            )
            self.db.execute(
                "update jobs set state='accepted',lease=null,sha=?,bytes=?,seconds=? where id=?",
                (sha, len(audio), frames / 24000, jid),
            )
            accepted += row["size"]
        return accepted, rejected
