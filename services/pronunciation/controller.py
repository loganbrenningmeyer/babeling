"""Local private staging. Only --launch can create or start a Salad group."""

import argparse
import fcntl
import http.client
import json
import os
import re
import secrets
import signal
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import wait_cost
from adaptive import Adaptive, lifetime, reservations, reserved
from downloads import poll
from fleet import Fleet, digest, shutil, verify
from prepare import default, fetch, pilot

TERMINAL = {"failed", "stopped", "succeeded"}


def serve(fleet, port, lock):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            try:
                self.connection.settimeout(45)
                n = int(self.headers["Content-Length"])
                if not 0 < n <= 32000000 or self.path not in (
                    "/next",
                    "/event",
                    "/audio",
                    "/input",
                ):
                    raise ValueError()
                token = self.headers["Authorization"]
                if not token or not token.startswith("Bearer "):
                    raise PermissionError()
                x = json.loads(self.rfile.read(n))
                started = time.monotonic()
                with lock, fleet.db:
                    fleet.received_at = started
                    result = fleet.handle(
                        self.headers["X-Worker"],
                        token[7:],
                        self.headers["X-Session"],
                        self.path[1:],
                        x,
                    )
                payload = json.dumps(result).encode()
            except PermissionError:
                return self.send_error(403)
            except (KeyError, TypeError, ValueError, IndexError):
                return self.send_error(400)
            except Exception as exc:
                print("Receiver error", type(exc).__name__)
                return self.send_error(503)
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def api(path, body=None):
    c = http.client.HTTPSConnection("api.salad.com", timeout=15)
    try:
        c.request(
            "GET" if body is None else "POST",
            "/api/public/organizations/babeling/" + path,
            None if body is None else json.dumps(body),
            headers={
                "Salad-Api-Key": os.environ["SALADCLOUD_API_KEY"],
                "Content-Type": "application/json",
            },
        )
        r = c.getresponse()
        data = r.read()
        if r.status >= 300:
            raise RuntimeError("Salad HTTP " + str(r.status))
        return json.loads(data) if data else {}
    finally:
        c.close()


groups = "projects/default/containers"


PRICE_LIMIT = {"batch": 0.09, "low": 0.127}


def price(priority="batch"):
    gpu = next(
        g for g in api("gpu-classes")["items"] if g["name"] == "RTX 3090 (24 GB)"
    )
    rate = float(next(p["price"] for p in gpu["prices"] if p["priority"] == priority))
    if not 0 < rate <= PRICE_LIMIT[priority]:
        raise ValueError("Review current price")
    return gpu["id"], rate


def spent(db):
    now=time.time()
    return db.execute(
        "select coalesce(sum(rate*(coalesce(stop,?)-start)/3600),0) from charges",
        (now,),
    ).fetchone()[0] - wait_cost.credit(db,now)


def stop(db, n, lock=None):
    path = groups + "/" + n
    state = api(path)["current_state"]["status"]
    if state in TERMINAL:
        with lock or threading.RLock(), db:
            db.execute(
                "update charges set stop=? where id=? and stop is null",
                (time.time(), n),
            )
        return True
    if state in ("running", "deploying"):
        api(path + "/stop", {})
    return False


def open_groups(db):
    return [r[0] for r in db.execute("select id from charges where stop is null")]


def drain(db):
    for _ in range(24):
        if not open_groups(db):
            return
        for n in open_groups(db):
            try:
                stop(db, n)
            except Exception as e:
                print("Check group", n, type(e).__name__)
        time.sleep(5)
    if open_groups(db):
        raise RuntimeError("Confirm shutdown in Salad: " + str(open_groups(db)))


def registry_auth(image):
    if os.getenv("SALAD_REGISTRY_AUTH"):
        return json.loads(os.environ["SALAD_REGISTRY_AUTH"])
    if image.startswith("ghcr.io/loganbrenningmeyer/babeling-pronunciation@sha256:"):
        user = "loganbrenningmeyer"
        password = subprocess.check_output(
            [
                "security",
                "find-generic-password",
                "-a",
                user,
                "-s",
                "babeling-ghcr-pull",
                "-w",
            ],
            text=True,
        ).strip()
        if not password:
            raise ValueError("Empty GHCR pull credential")
        return {"basic": {"username": user, "password": password}}
    return None


class CapacityWait(RuntimeError):
    pass


def sentence_headroom():
    """One replica per group. Leave two slots for other deployments."""
    quotas = api("quotas").get("container_groups_quotas", {})
    total = quotas.get("container_replicas_quota")
    used = quotas.get("container_replicas_used")
    if type(total) is not int or type(used) is not int or min(total, used) < 0:
        raise ValueError("Cannot confirm organization replica capacity")
    return max(0, min(total, 50) - used - 2)


def launch(f, args, lock, *, admission=None):
    priority = getattr(args, "priority", "batch")
    gpu, rate = price(priority)
    token = secrets.token_hex(32)
    # Bound each allocation independently even if the controller disappears.
    with lock:
        now = time.time()
        groups_open = reservations(f.db)
        remaining = args.budget - spent(f.db) - reserved(groups_open, now)
        target = args.slots if getattr(args, "maintenance", False) else args.candidates
        reserve = max(target - len(groups_open), 1)
        life = min(args.life, int(3600 * remaining / (rate * reserve)) - 180)
        if getattr(args, "adaptive", False):
            life = lifetime(
                args.life,
                groups_open,
                now,
                3600 * remaining / rate,
                target,
                f.scaler.launches,
            )
            f.scaler.last_launch = now
    if life < 900:
        return False  # Let existing workers continue within their reservations.
    sentence = getattr(args, "sentence", False)
    shared = sentence or getattr(args,"expansion",None) or getattr(args,"arabic",False)
    if shared and (
        len(groups_open) >= getattr(args, "max_groups", args.candidates)
        or not sentence_headroom()
    ):
        raise CapacityWait("Waiting for shared replica capacity")
    n = ("babel-sent-" if sentence else "babel-tts-") + secrets.token_hex(6)
    image = os.environ["BABELING_TTS_IMAGE"]
    env = dict(
        URL=args.url,
        AUTH=token,
        NAME=n,
        SECONDS_LIMIT=str(life),
        STOP_AT=str(int(time.time()) + life),
        MODEL="silma-v1" if getattr(f, "arabic", False) else "1.7B",
        SUITE="fleet",
        HF_HUB_OFFLINE="1",
        ATTENTION="sdpa",
    )
    container = dict(
        image=image,
        priority=priority,
        resources=dict(
            cpu=4, memory=12288, gpu_classes=[gpu], storage_amount=21474836480
        ),
        command=["python", "/opt/babeling/silma_worker.py" if env["MODEL"] == "silma-v1" else "/opt/babeling/worker.py"],
        environment_variables=env,
    )
    credentials = registry_auth(image)
    if credentials:
        container["registry_authentication"] = credentials
    api(
        groups,
        dict(
            name=n,
            autostart_policy=False,
            restart_policy="never",
            replicas=1,
            container=container,
        ),
    )
    path = groups + "/" + n
    for poll in range(180):
        group = api(path)
        if (getattr(args, "adaptive", False) or shared) and (args.folder/"STOP").exists():
            return False
        if group.get("priority", "batch") != priority:
            raise ValueError("Unexpected Salad priority before start")
        state = group["current_state"]
        if state["status"] == "stopped":
            break
        if state["status"] == "failed":
            raise RuntimeError("Image import failed: " + n)
        if poll % 6 == 0:
            print(n, state["status"], state.get("description", "")[:80])
        time.sleep(5)
    else:
        raise RuntimeError("Pending group " + n)
    # Image import can take minutes. Recheck before reserving and starting.
    if shared and not sentence_headroom():
        raise CapacityWait("Replica capacity changed during import")
    with lock:
        with f.db:
            if getattr(args, "adaptive", False):
                now = time.time()
                existing = reservations(f.db)
                projected = (
                    spent(f.db)
                    + reserved(existing, now)
                    + rate * (int(env["STOP_AT"]) + 180 - now) / 3600
                )
                if (
                    (args.folder / "STOP").exists()
                    or len(existing) >= (getattr(args, "max_groups", args.candidates) if sentence else 32)
                    or f.db.execute("select count(*) from workers where stage in ('launch','loading','testing','recheck')").fetchone()[0]>=12
                    or projected > args.budget
                    or int(env["STOP_AT"]) - now < 840
                ):
                    return False
            if admission:
                f.db.execute("begin immediate")
                if not admission():
                    return False
            f.insert_worker(n, token)
            f.db.execute(
                "insert into charges values(?,?,null,?)", (n, time.time(), rate)
            )
            f.db.execute(
                "insert into meta values(?,?)",
                ("until:" + n, str(int(env["STOP_AT"]) + 180)),
            )
    api(path + "/start", {})
    print("Screening", n)
    return True


def check_interruptions(f, lock, now):
    """Query Salad without holding the receiver lock. Ignore stale observations."""
    db = f.db
    with lock:
        quiet = db.execute(
            "select id,session,seen from workers where stage='active' and seen<=?",
            (now - 180,),
        ).fetchall()
    for name, session, seen in quiet:
        path = groups + "/" + name
        try:
            status = api(path)["current_state"]["status"]
            stopped = status in TERMINAL
            if not stopped:
                instances = api(path + "/instances")["instances"]
                if len(instances) != 1:
                    continue
                inst = instances[0]
                if (inst.get("state") not in {"downloading", "creating", "allocating"}
                        or inst.get("started") is not False or inst.get("ready") is not False):
                    continue
        except (OSError, RuntimeError, http.client.HTTPException, ValueError, KeyError, TypeError) as exc:
            print("Status check deferred", name, type(exc).__name__)
            continue
        with lock, db:
            if not db.execute(
                "select 1 from workers where id=? and stage='active' and session=? and seen=?",
                (name, session, seen),
            ).fetchone():
                continue
            f.retire(name)
            f.expire(time.time())
            if not stopped:
                # Salad is already replacing this instance. Reserve its slot
                # until startup timeout and require a fresh session and probes.
                db.execute(
                    """update workers set stage='launch',session=null,probes='{}',
                       passrate=null,wordrate=null,slow=0 where id=?""", (name,)
                )
            print("Confirmed interruption", name, "stopped" if stopped else "restarting")


def schedule(f, args, lock):
    db = f.db
    rate_limit = PRICE_LIMIT[getattr(args, "priority", "batch")]
    launches = getattr(args, "prior_launches", 0)
    args.maintenance = getattr(args, "maintenance", False)
    scaler = None
    if getattr(args, "adaptive", False):
        with lock:
            scaler = f.scaler or Adaptive(f, args, time.time())
    unlimited = scaler is not None and args.max_launches==0
    next_wait_check=0
    pending_credit={}
    credit_thread=None
    next_check = 0
    while not (args.folder / "STOP").exists():
        if unlimited and time.monotonic()>=next_wait_check and (not credit_thread or not credit_thread.is_alive()):
            with lock,db:
                wait_cost.save(db,pending_credit)
                pending_credit.clear()
                rows=db.execute("""select id,start,stop from charges where
                    (stop is null or stop>?) and not exists
                    (select 1 from meta where key='wait:'||charges.id)""",(time.time()-600,)).fetchall()
            def reconcile(batch):
                try:
                    pending_credit.update(wait_cost.fetch_wait(api,batch))
                except Exception as exc:
                    print("Waiting time verification deferred",type(exc).__name__)
            credit_thread=threading.Thread(target=reconcile,args=(rows,),daemon=True)
            credit_thread.start()
            next_wait_check=time.monotonic()+120
        if time.monotonic() >= next_check:
            check_interruptions(f, lock, time.time())
            if scaler:
                poll(f, lock, lambda name: api(groups + "/" + name + "/instances"))
            next_check = time.monotonic() + 30
        with lock, db:
            now = time.time()
            if scaler:
                old_slots = args.slots
                desired = scaler.update(
                    f, args, now, spent(db), float("inf") if unlimited else args.max_launches - launches
                )
                # A reduced ceiling must also release surplus pending deployments.
                extras = len(open_groups(db)) - args.slots - min(2, len(scaler.due))
                if extras > 0 and old_slots > args.slots:
                    for (name,) in db.execute(
                        "select id from workers where stage='launch' order by started desc limit ?",
                        (extras,),
                    ).fetchall():
                        f.retire(name)
                # Stop assigning work early enough to finish the last upload.
                db.execute("""update workers set stage='draining' where stage='active'
                    and id in (select id from charges join meta on key='until:'||id
                    where stop is null and cast(value as real)<=?)""",(now+360,))
            f.tick(now)
            if not db.execute(
                "select 1 from jobs where state in ('pending','leased') limit 1"
            ).fetchone():
                break
            active = db.execute(
                "select count(*) from workers where stage='active' and seen>?", (now - 180,)
            ).fetchone()[0]
            if not scaler and active >= args.slots:
                args.maintenance = True
                # Close excess startups after the initial competition. Let
                # probes already running finish and challenge the incumbents.
                for (name,) in db.execute(
                    "select id from workers where stage in ('launch','loading')"
                ).fetchall():
                    f.retire(name)
            retire = [
                r[0]
                for r in db.execute(
                    """select w.id from workers w join charges c on c.id=w.id
    join meta m on m.key='until:'||w.id where c.stop is null and (w.stage='retired' or ?>cast(m.value as real)-240)""",
                    (now,),
                )
            ]
            for n in retire:
                f.retire(n)
            count = db.execute(
                "select count(*) from workers where stage!='retired'"
            ).fetchone()[0]
            if spent(db) + rate_limit * len(open_groups(db)) * 180 / 3600 >= args.budget:
                break
        for n in retire:
            try:
                stop(db, n, lock)
            except (OSError, RuntimeError, http.client.HTTPException, ValueError) as exc:
                print("Retrying shutdown", n, type(exc).__name__)
        # After first reaching capacity, count all in-flight replacements.
        # Stopping groups also occupy capacity until shutdown is confirmed.
        target = desired if scaler else (args.slots if args.maintenance else args.candidates)
        if (
            len(open_groups(db)) < target
            and count < target
            and db.execute(
                "select 1 from jobs where state='pending' limit 1"
            ).fetchone()
        ):
            if not unlimited and launches >= args.max_launches:
                if count == 0:
                    print("Launch limit reached", launches)
                    break
            elif (
                spent(db) + rate_limit * (len(open_groups(db)) + 1) * 360 / 3600 < args.budget
            ):
                try:
                    launched = launch(f, args, lock)
                except CapacityWait as exc:
                    print(exc)
                    time.sleep(10)
                    continue
                except (OSError, RuntimeError, http.client.HTTPException, ValueError) as exc:
                    # A start response can be lost after registration. Reconcile
                    # the recorded charge before requesting another candidate.
                    launches += 1
                    if scaler:
                        scaler.failed_start(time.time())
                    print("Recruitment deferred", type(exc).__name__)
                    time.sleep(15)
                    continue
                if not launched:
                    if not count and not open_groups(db):
                        break
                    time.sleep(5)
                    continue
                launches += 1
            elif not count:
                break
        time.sleep(5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=default)
    parser.add_argument(
        "--store",
        type=Path,
        default=Path(
            os.getenv(
                "AUDIO_STORE",
                str(Path.home() / "Library/Application Support/Babeling/Audio First"),
            )
        ),
    )
    parser.add_argument("--url", default=os.getenv("BABELING_TTS_URL", ""))
    parser.add_argument("--port", type=int, default=57849)
    parser.add_argument(
        "--adaptive", action="store_true", help="Audio First passage scaling, 6 to 24"
    )
    parser.add_argument("--fixed-target", action="store_true", help="Keep target subject to live ceiling and budget")
    parser.add_argument("--slots", type=int, default=2)
    parser.add_argument("--candidates", type=int, default=5)
    parser.add_argument("--max-launches", type=int, default=12)
    parser.add_argument("--life", type=int, default=12 * 3600)
    parser.add_argument("--priority", choices=PRICE_LIMIT, default="batch")
    parser.add_argument("--budget", type=float, default=1)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--launch", action="store_true")
    action.add_argument("--check-cloud", action="store_true")
    parser.add_argument("--shutdown", action="store_true")
    parser.add_argument("--arabic", action="store_true")
    parser.add_argument("--sentence", action="store_true")
    parser.add_argument("--expansion", choices=["ko","pt","ja"])
    args = parser.parse_args()
    if not (args.folder / "queue.db").is_file():
        parser.error("Prepare queue first")
    if args.expansion:
        import expansion
        if (args.sentence or args.arabic or args.adaptive or args.folder.name not in ("full","rehearsal")
                or args.folder.resolve()!=expansion.OUT / args.expansion / args.folder.name):
            parser.error("Use the dedicated expansion profile")
    if args.sentence:
        import sentence_queue as sq
        if (args.folder.resolve() != sq.FOLDER or args.arabic or not args.adaptive
                or args.store.resolve() != sq.FOLDER / "masters" or args.budget > 5
                or args.slots not in (6, 12, 24) or args.candidates != 24 or not args.fixed_target
                or args.port != 57850):
            parser.error("Use the dedicated sentence-24 profile and isolated store")
        # Hard ceiling on open groups, to share the account with another run.
        args.max_groups = int(os.getenv("BABELING_SENTENCE_GROUPS") or args.candidates)
        if not 1 <= args.max_groups <= args.candidates:
            parser.error("Invalid sentence group limit")
    if args.fixed_target and not args.adaptive:
        parser.error("--fixed-target requires --adaptive")
    if args.adaptive and (args.arabic or args.priority != "low" or args.slots not in (6,12,24)
                          or (not args.sentence and args.folder.resolve()!=default.resolve()) or args.candidates<24):
        parser.error("Adaptive mode requires Audio First, low priority, 6, 12 or 24 slots and >=24 candidates")
    if not (
        1 <= args.slots <= args.candidates and (args.candidates <= args.max_launches or (args.adaptive and args.max_launches==0))
        and 900 <= args.life <= 86400
        and 0 < args.budget <= (30 if args.adaptive else 25 if args.priority == "low" and args.folder.resolve() == default.resolve() else 20)
    ):
        parser.error("Invalid fleet limits")
    with (args.folder / "controller.lock").open("a") as file:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fleet = Fleet(args.folder, args.store, args.slots)
        try:
            if args.sentence != fleet.sentence:
                parser.error("Queue and sentence profile do not match")
            if args.sentence and not args.shutdown:
                sq.check(fleet.db)
                if os.getenv("BABELING_TTS_IMAGE") != sq.IMAGE:
                    parser.error("Wrong sentence image")
                if not sentence_headroom():
                    parser.error("No replica headroom. Leave two slots free.")
            run_controller(parser, args, fleet)
        finally:
            fleet.db.close()


def run_controller(parser, args, f):
    db = f.db
    if f.expansion != args.expansion or f.arabic != args.arabic:
        parser.error("Queue and engine do not match")
    if args.shutdown:
        drain(db)
        with db:
            db.execute("update workers set stage='retired'")
        return
    if open_groups(db):
        parser.error("Use --shutdown to reconcile previous groups first")
    if args.expansion:
        import expansion
        if os.environ.get("BABELING_TTS_IMAGE") != expansion.worker_image(args.expansion):
            parser.error("Unexpected expansion worker image")
        signature = expansion.validate_launch(db,args)
    elif args.arabic:
        from arabic import OUT, verified_signature, REHEARSAL_COUNT
        scope = db.execute("select value from meta where key='scope'").fetchone()[0]
        if scope == "rehearsal" and args.folder.resolve() == (OUT / "paired-sample" / scope).resolve():
            from arabic_bench import verify as verify_sample
            if args.budget > 0.50 or args.slots != 1:
                parser.error("Sample runs require one slot and a maximum $0.50 budget")
            signature = verify_sample()
        elif scope in ("full", "rehearsal") and args.folder.resolve() == (OUT / scope).resolve():
            signature = verified_signature()
        else:
            parser.error("Unexpected Arabic queue")
    else:
        release = json.loads((args.folder / "published.json").read_text())
        if fetch() != release:
            parser.error("Publication changed. Prepare a new queue.")
        voices = json.loads((pilot / "manifest.json").read_text())["voices"]
        signature = digest(
            json.dumps([release, voices, f.source["refs"]], sort_keys=True).encode()
        )
    if (
        db.execute("select value from meta where key='signature'").fetchone()[0]
        != signature
    ):
        parser.error("Reference or release changed")
    if not args.store.is_dir():
        parser.error("Mount storage first")
    with db:
        db.execute("update workers set stage='retired'")
        db.execute("update leases set expires=0")
        f.expire(time.time())
    store_id = str(args.store.resolve())
    old_store = db.execute("select value from meta where key='store'").fetchone()
    if old_store and old_store[0] != store_id:
        parser.error("Resume with the original audio store")
    verify(db, args.store)
    if args.expansion and not db.execute("select 1 from jobs where state='pending'").fetchone():
        parser.error("No pending expansion jobs")
    if f.sentence:
        with db:
            db.execute("""update jobs set state='excluded' where state='pending'
                and id in (select job from sentences where selected=0)""")
        if not db.execute("select 1 from jobs where state='pending'").fetchone():
            parser.error("No pending sentences")
    pending = db.execute(
        "select kind,count(*),sum(size) from jobs where state='pending' group by kind"
    ).fetchall()
    # Extrapolate aggregate FLAC storage by kind, allowing 25% over the
    # measured rehearsal means of 23,185 and 18,084 bytes per second.
    audio_first = f.expansion or f.sentence or (args.folder.resolve() == default.resolve() and not args.arabic)
    rates = {"passage": 29000, "word": 22700}
    reserve = sum(
        (size / (5 if f.expansion=="ja" else 14) if kind == "passage" else count * (2 if f.expansion=="ja" else 1.5))
        * (rates[kind] if audio_first else 48000)
        for kind, count, size in pending
    ) + (12 if audio_first else 2) * 1024**3
    print(
        "Verified remaining work",
        list(map(tuple, pending)),
        "Conservative disk check (GiB)",
        round(reserve / 1024**3, 1),
    )
    issues = []
    if shutil.disk_usage(args.store).free < reserve:
        issues.append("insufficient staging space")
    if not re.fullmatch(
        r"[^\s]+@sha256:[a-f0-9]{64}", os.getenv("BABELING_TTS_IMAGE", "")
    ):
        issues.append("missing registry digest")
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(:[0-9]+)?", args.url):
        issues.append("missing HTTPS endpoint")
    if (args.folder / "STOP").exists():
        issues.append("STOP present")
    if not os.getenv("SALADCLOUD_API_KEY"):
        issues.append("missing Salad credentials")
    if issues:
        parser.error(", ".join(issues))
    if not args.arabic and not args.launch and not args.check_cloud:
        print("Local preflight passed. No launch.")
        return
    if not args.expansion and not db.execute(
        "select 1 from meta where key='scope' and value='rehearsal'"
    ).fetchone():
        rehearsal = OUT / "rehearsal" if args.arabic else default.parent / "audio-first-rehearsal"
        import sqlite3

        prior = sqlite3.connect(
            (rehearsal / "queue.db").as_uri() + "?mode=ro", uri=True
        )
        if (
            prior.execute(
                "select count(*) from jobs where state='accepted'"
            ).fetchone()[0]
            != (REHEARSAL_COUNT if args.arabic else 85)
            or prior.execute("select value from meta where key='image'").fetchone()
            != (os.environ["BABELING_TTS_IMAGE"],)
            or prior.execute("select value from meta where key='signature'").fetchone()
            != (signature,)
        ):
            parser.error("Verify the matching rehearsal first")
        if args.arabic:
            from arabic import rehearsal_audio
            from arabic_qc import verify as verify_arabic_qc
            if db.execute("select 1 from jobs where reason='numeric reading required' limit 1").fetchone():
                parser.error("Review numeric readings and prepare a fresh Arabic queue first")
            verify_arabic_qc(rehearsal)
            for _ in rehearsal_audio(prior, args.store):
                pass
        prior.close()
    if not args.launch and not args.check_cloud:
        print("Arabic local preflight passed. No launch.")
        return
    if args.launch:
        with db:
            db.execute(
                "insert or ignore into meta values('image',?)",
                (os.environ["BABELING_TTS_IMAGE"],),
            )
            if (
                db.execute("select value from meta where key='image'").fetchone()[0]
                != os.environ["BABELING_TTS_IMAGE"]
            ):
                parser.error("Image changed")
            db.execute("insert or replace into meta values('priority',?)", (args.priority,))
            db.execute(
                "insert or replace into meta values('budget',?)", (str(args.budget),)
            )
        with db:
            db.execute("insert or ignore into meta values('store',?)", (store_id,))
    lock = threading.RLock()
    server = serve(f, args.port, lock)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        # Verify the exact tunnel terminates at this controller before allocating.
        challenge = secrets.token_hex(24)
        with db:
            db.execute("delete from workers where id='preflight'")
        f.register("preflight", challenge)
        headers = {
            "Authorization": "Bearer " + challenge,
            "X-Worker": "preflight",
            "X-Session": "verify",
        }
        req = urllib.request.Request(
            args.url + "/event", b'{"event":"start"}', headers=headers
        )
        for attempt in range(12):
            try:
                with urllib.request.urlopen(req, timeout=20) as response:
                    response.read()
                break
            except urllib.error.URLError:
                if attempt == 11:
                    raise
                time.sleep(5)
        if not db.execute(
            "select 1 from workers where id='preflight' and session='verify'"
        ).fetchone():
            raise RuntimeError("Wrong tunnel")
        with db:
            db.execute("delete from workers where id='preflight'")
        try:
            urllib.request.urlopen(
                urllib.request.Request(args.url + "/input", b"{}"), timeout=15
            )
        except urllib.error.HTTPError as e:
            if e.code != 403:
                raise
        else:
            raise RuntimeError("Endpoint is not protected")
        if args.check_cloud:
            registry_auth(os.environ["BABELING_TTS_IMAGE"])
            price(args.priority)
            print(
                "Salad price, credential lookup and authenticated tunnel checked. No GPU started."
            )
            return
        schedule(f, args, lock)
    finally:
        server.shutdown()
        server.server_close()
        drain(db)
        with db:
            db.execute("update workers set stage='retired'")
        print("Stopped. Upper cost", spent(db))


if __name__ == "__main__":
    main()
