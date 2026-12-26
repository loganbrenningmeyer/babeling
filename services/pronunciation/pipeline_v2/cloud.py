"""Prepare, run and check V2 cloud queues. Only --launch can start a GPU.

export  QUEUE LANG [--sample N]   copy one language into a cloud folder
run     FOLDER --url URL          preflight, then launch with --launch --budget
check   FOLDER                    reject sentence takes that skipped words
status  FOLDER
"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import secrets
import signal
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

from fleet import clip, shutil, verify
from prepare import here, root

from . import arabic_image
from .cloud_queue import V2Fleet, export
from .pt_worker import worker_source

OUT = root / "outputs/pronunciation-v2/cloud"
IMAGE_PIN = here / "pipeline_v2/qwen-image.json"


def image(fleet):
    """Both engines need their published V2 image."""
    if fleet.arabic:
        if not arabic_image.PIN.exists():
            raise ValueError("Publish the V2 Arabic image first (pipeline_v2/arabic_image.sh)")
        pin = json.loads(arabic_image.PIN.read_text())
        voices = json.loads(fleet.db.execute("select value from meta where key='profiles'").fetchone()[0])
        if {p[1] for p in voices.values()} != {pin["image"]}:
            raise ValueError("Arabic folder predates the V2 image. Rebuild the queue and export it again.")
        return pin["image"]
    if not IMAGE_PIN.exists():
        raise ValueError("Publish the V2 Qwen image first (pipeline_v2/cloud_image.sh)")
    pin = json.loads(IMAGE_PIN.read_text())
    import hashlib

    if pin["worker_sha256"] != hashlib.sha256(worker_source().encode()).hexdigest():
        raise ValueError("V2 worker changed. Rebuild and repin the image.")
    return pin["image"]


def disk_needed(db):
    rows = db.execute(
        "select kind,count(*),sum(size) from jobs where state='pending' group by kind"
    ).fetchall()
    rate = {"passage": 29000, "word": 22700}
    return rows, sum(
        (size / 8 if kind == "passage" else count * 1.5) * rate[kind] for kind, count, size in rows
    ) + 12 * 1024**3


def run(args):
    import controller as c

    fleet = V2Fleet(args.folder, args.store, args.slots)
    db = fleet.db
    if args.shutdown:
        c.drain(db)
        with db:
            db.execute("update workers set stage='retired'")
        return
    if c.open_groups(db):
        raise SystemExit("Use --shutdown to reconcile previous groups first")
    args.store.mkdir(parents=True, exist_ok=True)
    pending, need = disk_needed(db)
    print("Pending", [tuple(r) for r in pending], "disk needed (GiB)", round(need / 1024**3, 1))
    issues = []
    try:
        os.environ["BABELING_TTS_IMAGE"] = image(fleet)
    except ValueError as exc:
        issues.append(str(exc))
    if shutil.disk_usage(args.store).free < need:
        issues.append("insufficient staging space")
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(:[0-9]+)?", args.url):
        issues.append("missing HTTPS endpoint")
    if not os.getenv("SALADCLOUD_API_KEY"):
        issues.append("missing Salad credentials")
    if (args.folder / "STOP").exists():
        issues.append("STOP present")
    if args.launch and not args.budget:
        issues.append("set --budget to the approved dollar limit")
    if args.adaptive and db.execute(
        "select 1 from jobs where kind='word' and state in ('pending','leased') limit 1"
    ).fetchone():
        issues.append("finish the words before --adaptive")
    if issues:
        raise SystemExit("Not ready: " + ", ".join(issues))
    if not args.launch and not args.check_cloud:
        print("Local preflight passed. No launch.")
        return
    # Names and switches the V1 scheduler reads.
    args.sentence, args.arabic, args.expansion = False, fleet.arabic, fleet.lang
    args.fixed_target = args.adaptive
    args.candidates = max(args.candidates, 32) if args.adaptive else args.candidates
    args.max_launches = 0 if args.adaptive else args.max_launches
    with db:
        db.execute("update workers set stage='retired'")
        db.execute("update leases set expires=0")
        fleet.expire(time.time())
        db.execute("insert or ignore into meta values('store',?)", (str(args.store.resolve()),))
        db.execute("insert or ignore into meta values('image',?)", (os.environ["BABELING_TTS_IMAGE"],))
    stored = dict(db.execute("select * from meta"))
    if stored["store"] != str(args.store.resolve()) or stored["image"] != os.environ["BABELING_TTS_IMAGE"]:
        raise SystemExit("Resume with the original store and image")
    verify(db, args.store)
    lock = threading.RLock()
    server = c.serve(fleet, args.port, lock)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        check_tunnel(fleet, args.url)
        if args.check_cloud:
            c.registry_auth(os.environ["BABELING_TTS_IMAGE"])
            c.price(args.priority)
            print("Price, credential and tunnel checked. No GPU started.")
            return
        c.schedule(fleet, args, lock)
    finally:
        server.shutdown()
        server.server_close()
        c.drain(db)
        with db:
            db.execute("update workers set stage='retired'")
        print("Stopped. Upper cost", c.spent(db))


def check_tunnel(fleet, url):
    """The public URL must reach this controller and refuse strangers."""
    db, challenge = fleet.db, secrets.token_hex(24)
    with db:
        db.execute("delete from workers where id='preflight'")
        fleet.insert_worker("preflight", challenge)
    headers = {"Authorization": "Bearer " + challenge, "X-Worker": "preflight", "X-Session": "verify"}
    request = urllib.request.Request(url + "/event", b'{"event":"start"}', headers=headers)
    for attempt in range(12):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                response.read()
            break
        except urllib.error.URLError:
            if attempt == 11:
                raise
            time.sleep(5)
    if not db.execute("select 1 from workers where id='preflight' and session='verify'").fetchone():
        raise RuntimeError("Wrong tunnel")
    with db:
        db.execute("delete from workers where id='preflight'")
    try:
        urllib.request.urlopen(urllib.request.Request(url + "/input", b"{}"), timeout=15)
    except urllib.error.HTTPError as e:
        if e.code != 403:
            raise
    else:
        raise RuntimeError("Endpoint is not protected")


def check(folder, store, transcribe, limit=None):
    """Judge accepted sentence takes. A skipped phrase goes back to the queue."""
    from .words_check import longest_gap, omitted

    fleet_db = sqlite3.connect(folder / "queue.db", timeout=60)
    with closing(fleet_db) as db:
        lang = db.execute("select value from meta where key='lang'").fetchone()[0]
        rows = db.execute(
            """select j.id,j.sha,t.prompt from jobs j join takes t on t.job=j.id and t.sha=j.sha
            where j.state='accepted' and j.kind='passage'
            and not exists(select 1 from checks c where c.job=j.id and c.sha=j.sha)
            order by j.id limit ?""",
            (limit or -1,),
        ).fetchall()
        counts = {"passed": 0, "retry": 0, "quarantine": 0}
        for jid, sha, prompt in rows:
            heard = transcribe(clip(store, sha), lang)
            failed = omitted(lang, prompt, heard)
            with db:
                db.execute(
                    "insert into checks values(?,?,?,?,?)",
                    (jid, sha, "omitted" if failed else "passed", longest_gap(lang, prompt, heard), heard),
                )
                if not failed:
                    counts["passed"] += 1
                    continue
                db.execute(
                    """update jobs set attempt=attempt+1,reason='omitted words',sha=null,bytes=null,
                    seconds=null,state=case when attempt>=2 then 'quarantine' else 'pending' end
                    where id=? and sha=?""",
                    (jid, sha),
                )
                (state,) = db.execute("select state from jobs where id=?", (jid,)).fetchone()
                counts["quarantine" if state == "quarantine" else "retry"] += 1
    return counts


def rejudge(folder, store, apply):
    """Judge rejected takes again from their saved transcripts and restore passes.

    Nothing is transcribed or rendered. Without apply, only counts.
    """
    import soundfile as sf

    from .words_check import omitted

    with closing(sqlite3.connect(folder / "queue.db", timeout=60)) as db:
        lang = db.execute("select value from meta where key='lang'").fetchone()[0]
        rows = db.execute(
            """select c.job,c.sha,c.heard,t.prompt from checks c
            join jobs j on j.id=c.job join takes t on t.job=c.job and t.sha=c.sha
            where c.verdict='omitted' and j.reason='omitted words'
            and j.state in ('pending','quarantine') and j.sha is null"""
        ).fetchall()
        counts = {"restored": 0, "still rejected": 0}
        with db:
            for jid, sha, heard, prompt in rows:
                if omitted(lang, prompt, heard):
                    counts["still rejected"] += 1
                    continue
                counts["restored"] += 1
                if not apply:
                    continue
                path = clip(store, sha)
                if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                    raise RuntimeError(f"Master {sha} is damaged")
                info = sf.info(str(path))
                db.execute(
                    """update jobs set state='accepted',reason=null,attempt=attempt-1,
                    sha=?,bytes=?,seconds=? where id=?""",
                    (sha, path.stat().st_size, info.frames / info.samplerate, jid),
                )
                db.execute("update checks set verdict='passed' where job=? and sha=?", (jid, sha))
    return counts


def whisper_transcriber(model, device):
    import whisper

    engine = whisper.load_model(model, device=device)

    def transcribe(path, lang):
        return engine.transcribe(
            str(path), language=lang, fp16=device != "cpu", temperature=0,
            condition_on_previous_text=False,
        )["text"]

    return transcribe


def status(folder):
    with closing(sqlite3.connect((folder / "queue.db").as_uri() + "?mode=ro", uri=True)) as db:
        print(dict(db.execute("select * from meta where key in ('lang','scope','queue')")))
        for row in db.execute("select kind,state,count(*) from jobs group by 1,2 order by 1,2"):
            print(*row)
        for row in db.execute("select verdict,count(*) from checks group by 1"):
            print("word check", *row)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("export")
    p.add_argument("queue", type=Path)
    p.add_argument("lang", choices=["ar", "ja", "ko", "pt"])
    p.add_argument("--sample", type=int, help="rehearsal size per kind and narrator")
    for name in ("run", "check", "rejudge", "status"):
        p = sub.add_parser(name)
        p.add_argument("folder", type=Path)
        p.add_argument("--store", type=Path)
    p = sub.choices["run"]
    p.add_argument("--url", default=os.getenv("BABELING_TTS_URL", ""))
    p.add_argument("--port", type=int, default=57860)
    p.add_argument("--slots", type=int, default=1)
    p.add_argument("--candidates", type=int, default=2)
    p.add_argument("--max-launches", type=int, default=4)
    p.add_argument("--adaptive", action="store_true", help="passages only, up to 24 workers")
    p.add_argument("--priority", choices=["batch", "low"], default="low")
    p.add_argument("--budget", type=float, default=0)
    p.add_argument("--life", type=int, default=3600)
    action = p.add_mutually_exclusive_group()
    for flag in ("--launch", "--check-cloud", "--shutdown"):
        action.add_argument(flag, action="store_true")
    p = sub.choices["check"]
    p.add_argument("--model", default=str(Path.home() / ".cache/whisper/small.pt"))
    p.add_argument("--device", default="cpu")
    p.add_argument("--limit", type=int)
    sub.choices["rejudge"].add_argument("--apply", action="store_true", help="restore the passes")
    args = parser.parse_args()
    if args.action == "export":
        name = "rehearsal" if args.sample else "full"
        folder = OUT / args.queue.name[:8] / args.lang / name
        print(folder, export(args.queue.resolve(), args.lang, folder, args.sample))
        return
    args.folder = args.folder.resolve()
    store = args.store or args.folder / "masters"
    args.store = store.resolve()
    if args.action == "status":
        status(args.folder)
    elif args.action == "check":
        print(check(args.folder, args.store, whisper_transcriber(args.model, args.device), args.limit))
    elif args.action == "rejudge":
        print(rejudge(args.folder, args.store, args.apply))
    else:
        with (args.folder / "controller.lock").open("a") as lockfile:
            fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run(args)


if __name__ == "__main__":
    main()
