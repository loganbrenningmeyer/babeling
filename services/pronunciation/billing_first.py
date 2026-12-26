"""Read-only Salad lifecycle estimates for Audio First. Never cache log content."""
import datetime
import fcntl
import json
import sqlite3
import time

from controller import api
from prepare import default


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat(timespec="milliseconds")


def collect(rows, now):
    names = [r[0] for r in rows]
    names_filter = " OR ".join(f'resource.labels.container_group_name = "{n}"' for n in names)
    messages = ["Instance Running", "Instance Interrupted (Priority)", "Instance Interrupted (Node Offline)",
                "Instance Exited", "Instance Stopped", "Instance Allocated", "Container Group Stopped"]
    events = " OR ".join(f'json_log.message = "{m}"' for m in messages)
    result = api("log-entries", dict(start_time=iso(min(r[1] for r in rows)-5),
                 end_time=iso(now), query=f"({names_filter}) AND ({events})", page_size=100))
    if len(result["items"]) >= 100:
        raise ValueError("Incomplete lifecycle page")
    marks = {n: [] for n in names}
    for e in result["items"]:
        n = e["resource"]["labels"]["container_group_name"]
        marks[n].append((datetime.datetime.fromisoformat(e["time"]).timestamp(),
                         e["json_log"]["message"] == "Instance Running"))
    return marks


def running(marks, start, end):
    paid = 0
    since = None
    for t, on in sorted(marks + [(end, False)]):
        if t > end:
            break
        if on and since is None:
            since = max(start, t)
        elif not on and since is not None:
            paid += max(0, t - since)
            since = None
    return paid


def main():
    lock = (default/"billing.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    db = sqlite3.connect((default/"queue.db").as_uri()+"?mode=ro", uri=True)
    for _ in range(120):
        if db.execute("select 1 from charges where stop is null").fetchone():
            break
        if (default / "STOP").exists():
            return
        time.sleep(5)
    else:
        return
    cache = {}
    while True:
        now = time.time()
        rows = db.execute("select id,start,stop,rate from charges order by start desc").fetchall()
        fresh = [r for r in rows if not r[2] or r[0] not in cache or r[2] > now-180]
        for i in range(0,len(fresh),5):
            cache.update(collect(fresh[i:i+5], now))
        paid = wait = cost = 0
        for name, start, stop, rate in rows:
            end = stop or now
            secs = running(cache[name], start, end)
            paid += secs
            cost += rate * secs / 3600
            wait += end - start - secs
        tmp = default/"billing.tmp"
        tmp.write_text(json.dumps(dict(asof=now, paid=paid, wait=wait, cost=cost)))
        tmp.replace(default/"billing.json")
        if not any(not r[2] for r in rows):
            return
        time.sleep(90)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sentence", action="store_true")
    if parser.parse_args().sentence:
        from sentence_queue import FOLDER

        default = FOLDER
    while True:
        try:
            main()
            break
        except BlockingIOError:
            break
        except Exception as exc:
            print("Billing refresh deferred", type(exc).__name__)
            time.sleep(60)
