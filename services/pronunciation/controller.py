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
                with lock, fleet.db:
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


def price():
    gpu = next(
        g for g in api("gpu-classes")["items"] if g["name"] == "RTX 3090 (24 GB)"
    )
    rate = float(next(p["price"] for p in gpu["prices"] if p["priority"] == "batch"))
    if not 0 < rate <= 0.09:
        raise ValueError("Review current price")
    return gpu["id"], rate


def spent(db):
    return db.execute(
        "select coalesce(sum(rate*(coalesce(stop,?)-start)/3600),0) from charges",
        (time.time(),),
    ).fetchone()[0]


def stop(db, n):
    path = groups + "/" + n
    state = api(path)["current_state"]["status"]
    if state in TERMINAL:
        with db:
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


def launch(f, args, lock):
    gpu, rate = price()
    token = secrets.token_hex(32)
    # Bound each allocation independently even if the controller disappears.
    remaining = args.budget - spent(f.db)
    reserve = max(args.candidates - len(open_groups(f.db)), 1)
    for start, rate0, until in f.db.execute(
        "select start,rate,value from charges join meta on key='until:'||id where stop is null"
    ):
        remaining -= rate0 * max(0, float(until) - time.time()) / 3600
    life = min(args.life, int(3600 * remaining / (rate * reserve)) - 180)
    if life < 900:
        return False  # Let existing workers continue within their reservations.
    n = "babel-tts-" + secrets.token_hex(6)
    image = os.environ["BABELING_TTS_IMAGE"]
    env = dict(
        URL=args.url,
        AUTH=token,
        NAME=n,
        SECONDS_LIMIT=str(life),
        STOP_AT=str(int(time.time()) + life),
        MODEL="1.7B",
        SUITE="fleet",
        HF_HUB_OFFLINE="1",
        ATTENTION="sdpa",
    )
    container = dict(
        image=image,
        priority="batch",
        resources=dict(
            cpu=4, memory=12288, gpu_classes=[gpu], storage_amount=21474836480
        ),
        command=["python", "/opt/babeling/worker.py"],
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
        state = api(path)["current_state"]
        if state["status"] == "stopped":
            break
        if state["status"] == "failed":
            raise RuntimeError("Image import failed: " + n)
        if poll % 6 == 0:
            print(n, state["status"], state.get("description", "")[:80])
        time.sleep(5)
    else:
        raise RuntimeError("Pending group " + n)
    with lock:
        f.register(n, token)
        with f.db:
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


def schedule(f, args, lock):
    db = f.db
    launches = 0
    remaining_wave = args.candidates
    while not (args.folder / "STOP").exists():
        with lock, db:
            now = time.time()
            f.tick(now)
            if not db.execute(
                "select 1 from jobs where state in ('pending','leased') limit 1"
            ).fetchone():
                break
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
            if spent(db) + 0.09 * len(open_groups(db)) * 180 / 3600 >= args.budget:
                break
        for n in retire:
            with lock:
                stop(db, n)
        # Finish each sweep even if the earliest candidates filled all slots.
        # For replacements, scale the sweep to vacancies (two per missing GPU).
        if not remaining_wave and count < args.slots:
            missing = args.slots - count
            remaining_wave = (missing * args.candidates + args.slots - 1) // args.slots
        if (
            len(open_groups(db)) < args.candidates
            and remaining_wave
            and db.execute(
                "select 1 from jobs where state='pending' limit 1"
            ).fetchone()
        ):
            if launches >= args.max_launches:
                if count == 0:
                    break
            elif (
                spent(db) + 0.09 * (len(open_groups(db)) + 1) * 360 / 3600 < args.budget
            ):
                if not launch(f, args, lock):
                    if not count and not open_groups(db):
                        break
                    time.sleep(5)
                    continue
                launches += 1
                remaining_wave -= 1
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
    parser.add_argument("--slots", type=int, default=2)
    parser.add_argument("--candidates", type=int, default=5)
    parser.add_argument("--max-launches", type=int, default=12)
    parser.add_argument("--life", type=int, default=12 * 3600)
    parser.add_argument("--budget", type=float, default=1)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--launch", action="store_true")
    action.add_argument("--check-cloud", action="store_true")
    parser.add_argument("--shutdown", action="store_true")
    args = parser.parse_args()
    if not (args.folder / "queue.db").is_file():
        parser.error("Prepare queue first")
    if not (
        1 <= args.slots <= args.candidates <= args.max_launches
        and 900 <= args.life <= 86400
        and 0 < args.budget <= 20
    ):
        parser.error("Invalid fleet limits")
    file = (args.folder / "controller.lock").open("a")
    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    f = Fleet(args.folder, args.store, args.slots)
    db = f.db
    if args.shutdown:
        drain(db)
        with db:
            db.execute("update workers set stage='retired'")
        return
    if open_groups(db):
        parser.error("Use --shutdown to reconcile previous groups first")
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
    pending = db.execute(
        "select kind,count(*),sum(size) from jobs where state='pending' group by kind"
    ).fetchall()
    reserve = (
        sum((r[2] / 14 if r[0] == "passage" else r[1] * 1.5) * 48000 for r in pending)
        + 2 * 1024**3
    )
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
    if not args.launch and not args.check_cloud:
        print("Local preflight passed. No launch.")
        return
    if not db.execute(
        "select 1 from meta where key='scope' and value='rehearsal'"
    ).fetchone():
        rehearsal = default.parent / "audio-first-rehearsal"
        import sqlite3

        prior = sqlite3.connect(
            (rehearsal / "queue.db").as_uri() + "?mode=ro", uri=True
        )
        if (
            prior.execute(
                "select count(*) from jobs where state='accepted'"
            ).fetchone()[0]
            != 85
            or prior.execute("select value from meta where key='image'").fetchone()
            != (os.environ["BABELING_TTS_IMAGE"],)
            or prior.execute("select value from meta where key='signature'").fetchone()
            != (signature,)
        ):
            parser.error("Verify the matching rehearsal first")
        prior.close()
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
            price()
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
