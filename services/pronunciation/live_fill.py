"""One-run bridge for the pre-refill controller. Never leases or serves jobs."""
import fcntl
import os
import re
import threading
import time
from types import SimpleNamespace

from controller import api, groups, launch, open_groups, spent
from fleet import Fleet, digest
from prepare import default

# Bind to this launch only. Never follow a restart or a new tunnel.
first = "babel-tts-59b0dfaa459f"
pid = 37832


def main():
    helper = (default / "fill.lock").open("a")
    fcntl.flock(helper, fcntl.LOCK_EX | fcntl.LOCK_NB)
    owner = (default / "controller.lock").open("a")
    f = Fleet(default, default, 6)
    db = f.db
    start = db.execute("select start from charges where id=?", (first,)).fetchone()[0]
    def status():
        if (default / "STOP").exists() or int((default / "launch.pid").read_text()) != pid:
            return "done"
        os.kill(pid, 0)
        try:
            fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            return "done"
        active, live = db.execute(
            "select sum(stage='active'),count(*) from workers where stage!='retired'"
        ).fetchone()
        total = db.execute("select count(*) from charges where start>=?", (start,)).fetchone()[0]
        if (not live or active >= 6 or total >= 64 or spent(db) + .06 >= 20
                or not db.execute("select 1 from jobs where state='pending' limit 1").fetchone()):
            return "done"
        # Leave sub-six recruitment to the owner. Wait out any native sweep.
        if live < 6 or len(open_groups(db)) >= 12:
            return "wait"
        return "fill"

    if status() == "done":
        return
    name, key = db.execute("select id,token from workers where stage='active' limit 1").fetchone()
    image = db.execute("select value from meta where key='image'").fetchone()[0]
    container = api(groups + "/" + name)["container"]
    env = container["environment_variables"]
    if (digest(env["AUTH"].encode()) != key or container["image"] != image
            or not re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", env["URL"])
            or float(db.execute("select value from meta where key='budget'").fetchone()[0]) != 20):
        raise RuntimeError("Live configuration mismatch")
    os.environ["BABELING_TTS_IMAGE"] = image
    args = SimpleNamespace(url=env["URL"], life=43200, budget=20, candidates=12)
    lock = threading.RLock()
    while True:
        state = status()
        if state == "done":
            print("Finished recruiting")
            return
        if state == "fill":
            before = set(open_groups(db))
            def admit():
                return status() == "fill" and set(open_groups(db)) == before
            if launch(f, args, lock, admission=admit):
                print("Open groups", len(open_groups(db)))
        time.sleep(5)


if __name__ == "__main__":
    main()
