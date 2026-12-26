"""Cache MFA by master, transcript and narrator. Never mix models within a cut group."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import base64
import os
import io
import time
import json
import sqlite3
import subprocess
import tarfile
import tempfile
from pathlib import Path

import catalog  # isort: skip
import itertools

from repair_first import WORD, digest, require

from mfa_words import group

MODELS = {
    "deDE": ("german_mfa", "german_mfa"),
    "frFR": ("french_mfa", "french_mfa"),
    "itIT": ("italian_cv", "italian_cv"),
    "enGB": ("english_uk_mfa", "english_mfa"),
    "enUS": ("english_us_mfa", "english_mfa"),
    "esES": ("spanish_spain_mfa", "spanish_mfa"),
    "esMX": ("spanish_latin_america_mfa", "spanish_mfa"),
}


def remote(items, stores, models, host="pc"):
    script = base64.b64encode(
        Path(__file__).with_name("mfa_remote.py").read_bytes()
    ).decode()
    command = f"""wsl -e /home/logan/work/alice-align-1222/mfaenv/bin/python -c "import base64;exec(base64.b64decode('{script}'))" """
    with tempfile.TemporaryFile() as stream:
        labels = {}
        with tarfile.open(fileobj=stream, mode="w") as tf:
            for (campaign, _, h), v, t in items:
                path = stores[campaign] / h[:2] / h[2:4] / (h + ".flac")
                require(digest(path.read_bytes()) == h, "Local master drift")
                tf.add(path, arcname=h + ".flac")
                labels[h] = [v, " ".join(WORD.findall(t)).lower()]
            deadline = float(os.environ.get("B4_DEADLINE", 0))
            payload = json.dumps({"items": labels, "models": models, "deadline": deadline}).encode()
            info = tarfile.TarInfo("jobs.json")
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))
        stream.seek(0)
        raw = subprocess.check_output(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=10",
                "-o",
                "ServerAliveInterval=30",
                "pc",
                command,
            ] if host == "pc" else [
                str(Path.home() / ".babeling-mfa345/bin/python"),
                str(Path(__file__).with_name("mfa_remote.py").resolve()),
            ],
            stdin=stream,
            timeout=1800,
        )
    hashes, output = json.loads(raw)
    require(output and set(output) <= set(labels), "No matching MFA outputs")
    return hashes, output


class Provider:
    def __init__(self, root, stores):
        self.db = sqlite3.connect(root / "mfa345.db", timeout=90)
        self.db.execute(
            "create table if not exists alignment(id text primary key, marks text, source text)"
        )
        self.stores = stores
        self.db.execute(
            "create table if not exists failure(id text primary key,master text,voice text,transcript text,reason text,raw text,source text)"
        )
        self.root = root
        self.export()

    def export(self):
        tmp = self.root / "alignment-failures.tmp"
        with tmp.open("w") as f:
            for h, v, t, why, raw in self.db.execute(
                "select master,voice,transcript,reason,raw from failure"
            ):
                print(
                    json.dumps(
                        dict(
                            master=h,
                            voice=v,
                            text=t,
                            reason=why,
                            intervals=json.loads(raw),
                        ),
                        ensure_ascii=False,
                    ),
                    file=f,
                )
        tmp.replace(self.root / "alignment-failures.jsonl")

    @staticmethod
    def key(h, v, t):
        return catalog.key("mfa345", MODELS.get(v[:4]), h, v, t)

    def save(self, h, v, t, entries, source):
        try:
            require(entries, "missing_output")
            marks = group(t, entries)
            require(
                marks
                and all(0 <= a < b for a, b, _ in marks)
                and all(a[1] <= b[0] for a, b in itertools.pairwise(marks)),
                "invalid_intervals",
            )
        except ValueError as exc:
            marks = None
            self.db.execute(
                "insert or ignore into failure values(?,?,?,?,?,?,?)",
                (self.key(h, v, t), h, v, t, str(exc), json.dumps(entries), source),
            )
            source += ":" + str(exc)
        self.db.execute(
            "insert or ignore into alignment values(?,?,?)",
            (self.key(h, v, t), json.dumps(marks), source),
        )

    def get(self, h, v, t):
        record = self.db.execute(
            "select marks,source from alignment where id=?", (self.key(h, v, t),)
        ).fetchone()
        return (json.loads(record[0]), record[1]) if record else None

    def prepare(self, items, offline=False):
        pending = {}
        for ref, v, t in items:
            if v[:4] in MODELS and not self.get(ref[2], v, t):
                pending.setdefault(v[:4], {})[ref[2]] = (ref, v, t)
        if offline:
            return
        jobs = []
        for locale, by_hash in pending.items():
            values = list(by_hash.values())
            for i in range(0, len(values), 2400):
                jobs.append((locale, values[i:i+2400]))
        if not jobs:
            return
        if len(jobs) == 1 and len(jobs[0][1]) > 1:
            locale, values = jobs.pop()
            jobs = [(locale, values[::2]), (locale, values[1::2])]
        local = os.getenv("B4_MFA_LOCAL_ONLY") == "1"
        with ThreadPoolExecutor(1) as mac, ThreadPoolExecutor(1) as pc:
            futures = {}
            for i, (locale, chunk) in enumerate(jobs):
                host, pool = ("mac", mac) if i % 2 == 0 else ("pc", pc)
                if local:
                    host = "local"
                futures[pool.submit(self.run_batch, host, locale, chunk)] = host, locale, chunk
            for future in as_completed(futures):
                host, locale, chunk = futures[future]
                hashes, aligned = future.result()
                source = json.dumps(hashes, sort_keys=True)
                with self.db:
                    for ref, v, t in chunk:
                        self.save(ref[2], v, t, aligned.get(ref[2], []), source)
                self.export()
                print("MFA returned", host, locale, len(aligned), "of", len(chunk), flush=True)

    def run_batch(self, host, locale, chunk):
        delay = 30
        while True:
            deadline = float(os.environ.get("B4_DEADLINE", 0))
            if deadline and time.time() >= deadline - 120:
                raise TimeoutError("Trial nearing cutoff, leaving remaining batches for resume")
            print(f"MFA batch {host} {locale} {len(chunk)} {chunk[0][0][2][:12]}", flush=True)
            try:
                started = time.monotonic()
                result = remote(chunk, self.stores, MODELS[locale], host)
                print(f"MFA elapsed {host} {locale} {len(chunk)} {time.monotonic()-started:.2f}s", flush=True)
                return result
            except (subprocess.SubprocessError, ValueError, OSError) as exc:
                if str(exc) == "Local master drift":
                    raise
                print("MFA batch paused", host, locale, type(exc).__name__, "retry in", delay, flush=True)
                time.sleep(delay)
                delay = min(600, delay * 2)
