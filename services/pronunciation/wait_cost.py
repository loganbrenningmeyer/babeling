"""Reconcile only the first clearly matched download of each container group."""

import datetime
import time


def confirmed(events, start, end):
    # Missing/ambiguous history is charged in full. Allow for clock skew.
    events = sorted((t, msg) for t, msg in events if start - 5 <= t <= end)
    if [msg for _, msg in events[:3]] != [
        "Instance Allocated",
        "Instance Downloading",
        "Instance Running",
    ]:
        return 0
    return max(0, events[2][0] - max(events[1][0], start) - 60)


def fetch_wait(api, rows):
    now = time.time()

    def iso(t):
        return datetime.datetime.fromtimestamp(t, datetime.UTC).isoformat(
            timespec="milliseconds"
        )

    results = {}
    for offset in range(0, len(rows), 5):
        batch = rows[offset : offset + 5]
        names = " OR ".join(
            f'resource.labels.container_group_name = "{n}"' for n, _, _ in batch
        )
        messages = [
            "Instance Allocated",
            "Instance Downloading",
            "Instance Running",
            "Instance Interrupted (Priority)",
            "Instance Interrupted (Node Offline)",
            "Instance Exited",
            "Instance Stopped",
            "Container Group Stopped",
        ]
        query = " OR ".join(f'json_log.message = "{msg}"' for msg in messages)
        items = api(
            "log-entries",
            {
                "start_time": iso(min(t for _, t, _ in batch) - 5),
                "end_time": iso(now),
                "query": f"({names}) AND ({query})",
                "page_size": 100,
            },
        )["items"]
        if len(items) >= 100:
            continue
        for name, start, stop in batch:
            events = [
                (
                    datetime.datetime.fromisoformat(e["time"]).timestamp(),
                    e["json_log"]["message"],
                )
                for e in items
                if e["resource"]["labels"]["container_group_name"] == name
            ]
            seconds = confirmed(events, start, stop or now)
            if seconds:
                results[name] = seconds
    return results


def credit(db, now):
    return db.execute(
        """select coalesce(sum(c.rate*max(0,min(cast(m.value as real),
        coalesce(c.stop,?)-c.start))/3600),0) from charges c
        join meta m on m.key='wait:'||c.id""",
        (now,),
    ).fetchone()[0]


def save(db, seconds):
    db.executemany(
        "insert or ignore into meta values(?,?)",
        [("wait:" + name, str(s)) for name, s in seconds.items()],
    )
