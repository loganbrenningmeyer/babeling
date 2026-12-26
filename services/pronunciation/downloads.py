"""Track Salad pulls separately from authenticated worker heartbeats."""

import http.client
import math
import time
from dataclasses import dataclass

FRESH = 100


@dataclass
class Pull:
    instance: str
    state: str
    fraction: float
    observed: float
    anchor: float
    moved: float

    def fresh(self, now):
        return 0 <= now - self.observed <= FRESH

    def slow(self, age, now):
        return (
            self.fresh(now)
            and self.state == "downloading"
            and age >= 480
            and self.fraction < 0.8
            and (self.fraction * 1800 < age or now - self.moved >= 240)
        )

    def timeout(self, age, now):
        if self.fresh(now):
            if self.state == "downloading":
                if self.fraction < 0.80 and age >= 600 and now - self.moved >= 360:
                    return "stalled pull"
                if self.fraction >= 0.80 and now - self.moved < 600 and age < 2700:
                    return None
            elif (
                self.state in ("creating", "running")
                and now - self.moved < 600
                and age < 2700
            ):
                return None
        return "startup timeout" if age >= 1800 else None


def observe(old, item, now):
    ident = item["id"]
    state = item["state"]
    value = float(item["pulling_progress"])
    if not ident or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Invalid pull status")
    sample = Pull(ident, state, value, now, value, now)
    if (
        old
        and old.fresh(now)
        and old.instance == ident
        and old.state == state
        and old.fraction <= value < old.anchor + 0.01
    ):
        sample.anchor, sample.moved = old.anchor, old.moved
    return sample


def poll(f, lock, fetch):
    with lock:
        pending = list(f.db.execute("select id,seen from workers where stage='launch'"))
    for name, seen in pending:
        try:
            instances = fetch(name)["instances"]
            if len(instances) != 1:
                continue
            sample = observe(f.scaler.pulls.get(name), instances[0], time.time())
        except (
            OSError,
            RuntimeError,
            http.client.HTTPException,
            KeyError,
            TypeError,
            ValueError,
        ):
            continue
        with lock:
            if f.db.execute(
                "select 1 from workers where id=? and stage='launch' and seen=?",
                (name, seen),
            ).fetchone():
                f.scaler.pulls[name] = sample
