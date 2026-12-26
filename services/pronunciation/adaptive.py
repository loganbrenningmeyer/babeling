"""Budget-constrained passage scheduling. Called under the receiver lock."""

import json
import time
from statistics import median

STEPS = (6, 8, 12, 16, 24)
WINDOW = 300
RATE = 0.127


def ceiling(folder):
    try:
        value = int((folder / "scale-limit").read_text())
    except FileNotFoundError:
        return STEPS[-1]
    except (OSError, ValueError):
        return STEPS[0]
    return value if value in STEPS else STEPS[0]


def reservations(db):
    rows = db.execute("""select c.id, m.value, c.rate from charges c
        left join meta m on m.key='until:'||c.id where c.stop is null""")
    return {name: (float(end), rate) for name, end, rate in rows}


def reserved(groups, now):
    return sum(max(end - now, 0) * rate / 3600 for end, rate in groups.values())


def lifetime(life, groups, now, budget_sec, target, launches):
    # Leave room for subsequent stages even while only filling the baseline.
    # Never lengthen a deadline to avoid a collision.
    room = max(target - len(groups), 1)
    fair = budget_sec / max(
        min(
            (28 if launches == float("inf") else 24) - len(groups), max(1, launches - 2)
        ),
        room,
    )
    # Short reservations near the cap should still support filling this stage.
    seconds = min(life, int(budget_sec / room) - 180, max(3600, int(fair) - 180))
    ends = sorted((end for end, _ in groups.values()), reverse=True)
    for end in ends:
        if abs(now + seconds + 180 - end) < 180 and seconds > 2100:
            seconds = int(end - now) - 360
    return seconds


class Adaptive:
    def __init__(self, fleet, args, now):
        self.folder = args.folder
        self.db = db = fleet.db
        if db.execute("""select 1 from jobs where kind!='passage'
                and state in ('pending','leased','held') limit 1""").fetchone():
            raise ValueError("Passage-only scaling requires a finished word queue")
        self.left = db.execute("""select coalesce(sum(size),0) from jobs
            where state in ('pending','leased')""").fetchone()[0]
        self.target = (
            min(args.slots, ceiling(self.folder))
            if getattr(args, "adaptive", False)
            else STEPS[0]
        )
        self.fixed = args.slots if getattr(args,"fixed_target",False) else None
        self.started = self.since = self.stage = now
        self.members = ()
        self.previous = None
        self.failures = 0
        self.hold = 0
        self.reason = "Waiting for a steady cohort"
        self.pulls = {}
        self.scores = {}
        self.due = set()
        self.last = 0
        self.probe_factor = 1.0
        self.expired = 0
        self.stage_cost = None
        self.stage_left = self.left
        self.last_launch = 0
        self.cooldown = 0
        self.misses = 0
        self.known_active = set()
        self.last_retired = {
            r[0] for r in db.execute("select id from workers where stage='retired'")
        }
        with db:
            db.execute("""create table if not exists scale_uploads(
                at real, worker text, chars integer, rejected integer, latency real,
                batch text, session text)""")
            db.execute("create index if not exists scale_time on scale_uploads(at)")
        args.maintenance = True
        fleet.rank = self.rank
        fleet.scaler = self

    def failed_start(self, now):
        self.misses += 1
        if self.misses >= 5:
            self.cooldown = now + 600
            self.misses = 0
            print("Recruitment cooling down for ten minutes")

    def rank(self, row):
        # Prefer sustained accepted output over a short qualification probe.
        name = row["id"]
        speed = self.scores.get(name, row["passrate"] * self.probe_factor)
        return (name in self.due, -speed * (1.05 if row["stage"] == "active" else 1))

    def record(self, name, chars, rejected, latency, batch, session):
        self.db.execute(
            "insert into scale_uploads values(?,?,?,?,?,?,?)",
            (time.time(), name, chars, rejected, latency, batch, session),
        )

    def sample(self, start, now):
        chars, rejected, latency, batches = self.db.execute(
            """
            select coalesce(sum(chars),0),coalesce(sum(rejected),0),
                   coalesce(max(latency),0),count(distinct batch) from scale_uploads
            where at>=? and at<?""",
            (start, now),
        ).fetchone()
        return chars, rejected, latency, batches

    def decide(self, now, speed, efficiency, forecast, bad, limit, launches, free):
        if self.previous:
            target, prev_speed, prev_eff = self.previous
            if bad or speed <= prev_speed or efficiency < prev_eff:
                self.failures += 1
                self.reason = "Confirming throughput or efficiency regression"
                if self.failures >= 2:
                    self.target = target
                    self.previous = None
                    self.hold = now + 1800
                    self.reason = "Rolled back · 30 min cooldown"
                return
        self.failures = 0
        if bad:
            self.reason = "Hold · upload, quality or lease warning"
        elif self.target >= limit:
            self.reason = "At configured ceiling"
        elif now < self.hold:
            self.reason = "Hold · cooldown after rollback"
        else:
            next_size = STEPS[STEPS.index(self.target) + 1]
            extra = next_size - self.target
            # Allow ten minutes of deployment/screening per additional group.
            overhead = extra * RATE / 6
            if forecast + overhead > self.budget:
                self.reason = "Hold · measured completion cost exceeds headroom"
            elif launches < extra + 2 or free < extra * RATE * 0.55:
                self.reason = "Hold · insufficient launch or reservation headroom"
            elif self.left < speed * 1200:
                self.reason = "Hold · finishing queue"
            else:
                self.previous = self.target, speed, efficiency
                self.target = next_size
                self.reason = "Expanding · checking accepted output per dollar"

    def update(self, f, args, now, cost, launches):
        db = self.db
        self.budget = args.budget
        groups = reservations(db)
        reserve = reserved(groups, now)
        free = args.budget - cost - reserve
        limit = ceiling(self.folder)
        self.launches = launches
        if self.stage_cost is None:
            self.stage_cost = cost
        if self.fixed:
            self.target=min(limit,self.fixed)
            self.previous=None
            self.hold=0
        if limit < self.target:
            self.target = limit
            self.previous = None
            self.failures = 0
            self.reason = "Ceiling reduced · draining"
        rows = db.execute("""select id,stage,seen,session,passrate from workers
            where stage!='retired'""").fetchall()
        active = tuple(
            sorted(
                (n, s)
                for n, state, t, s, p in rows
                if state == "active" and now - t < 180
            )
        )
        retired = {
            r[0] for r in db.execute("select id from workers where stage='retired'")
        }
        for name in retired - self.last_retired - self.known_active:
            if f.sentence and db.execute("select 1 from meta where key=?",
                                         ("speed-rejected:"+name,)).fetchone():
                continue
            self.failed_start(now)
        self.last_retired = retired
        if any(n not in self.known_active for n, _ in active):
            self.misses = 0
        self.known_active.update(n for n, _ in active)
        starting = sum(
            state in ("launch", "loading", "testing", "recheck")
            for _, state, *_ in rows
        )
        steady = len(active) == self.target == len(groups) and len(rows) == self.target
        if not steady or self.members != active:
            self.members = active
            self.since = now
            self.expired = 0
            if steady:
                self.reason = "Measuring a five-minute window"
            if not steady and now >= self.hold:
                self.reason = "Waiting for steady workers"
        if now >= self.last + 30:
            self.last = now
            self.left = db.execute("""select coalesce(sum(size),0) from jobs
                    where state in ('pending','leased')""").fetchone()[0]
            start = max(self.started, now - 600)
            self.scores = {}
            for n, total, first, last, initial in db.execute(
                """select worker,sum(chars),
                    min(at),max(at),min(u.rowid) from scale_uploads u
                    join workers w on w.id=u.worker and w.session=u.session where at>=?
                    group by worker having count(distinct batch)>=5 and max(at)-min(at)>=120""",
                (start,),
            ):
                head = db.execute(
                    "select chars from scale_uploads where rowid=?", (initial,)
                ).fetchone()[0]
                self.scores[n] = max(0, (total - head) / (last - first))
            ratios = [
                self.scores[n] / p
                for n, st, _, _, p in rows
                if st == "active" and p and n in self.scores
            ]
            self.probe_factor = median(ratios) if ratios else 1.0
        if self.fixed:
            self.reason="Fixed target · efficiency rollback off"
        elif steady and now - self.since >= WINDOW:
            chars, rejected, delay, batches = self.sample(self.since, now)
            speed = chars / (now - self.since)
            efficiency = speed * 3600 / sum(rate for _, rate in groups.values())
            forecast = cost + self.left / max(1, efficiency)
            bad = (
                delay > 5
                or self.expired
                or batches < self.target * 3
                or rejected > max(2, batches * 0.16)
                or speed <= 0
            )
            if self.previous:
                # Amortize the cost of the ramp over the remaining queue.
                # Do not promote an apparently fast cohort that is projected
                # to cost more overall than retaining its predecessor.
                _, _, baseline = self.previous
                bad = bad or forecast > self.stage_cost + self.stage_left / baseline
            self.decide(now, speed, efficiency, forecast, bad, limit, launches, free)
            self.since = now
            self.expired = 0
        if args.slots != self.target:
            self.stage, self.stage_cost = now, cost
            self.stage_left = self.left
            self.members = ()
            print("Adaptive target", self.target, self.reason)
        args.slots = f.slots = self.target

        # Prequalify at most two successors. A ready successor displaces only
        # an expiring incumbent. Existing leases finish in Fleet.tick.
        self.due = {n for n, _ in active if n in groups and groups[n][0] - now <= 900}
        overlap = (
            min(2, len(self.due)) if free >= RATE * 0.55 and self.left > 180000 else 0
        )
        waiting = {n: now - t for n, st, t, _, _ in rows if st == "launch"}
        self.pulls = {n: p for n, p in self.pulls.items() if n in waiting}
        slow = [n for n, p in self.pulls.items() if p.slow(waiting[n], now)]
        # Race up to two slow downloads. Never lease above the productive target.
        spares = 0
        if (
            slow
            and len(active) < self.target
            and free >= RATE
            and launches > 4
            and self.left > self.target * 120000
            and now >= self.hold
        ):
            spares = min(
                len(slow), 2 - overlap, len(waiting), self.target - len(active)
            )
            self.reason = "Slow downloads · recruiting in parallel"
        if len(active) >= self.target and not overlap:
            for name in slow:
                f.retire(name)
                print("Releasing slow surplus download", name)
        # Screen more candidates than vacancies while filling the 12-worker tier.
        # Count every open group, including those still stopping.
        if (
            self.target in (12, 24)
            and free >= RATE * 2
            and launches > 8
            and self.left > 1500000
            and now >= self.hold
        ):
            vacancies = max(0, self.target - len(active))
            spares = max(spares, min(self.target // 3 - overlap, vacancies))
        desired = min(self.target + overlap + spares, 32)
        if self.target in (12, 24) and len(active) >= self.target and not overlap:
            for name in waiting:
                if name not in slow:
                    f.retire(name)
                    print("Releasing surplus startup", name)
        # A single challenger is worthwhile only for a persistent outlier
        # with enough runway to recover screening cost.
        rates = [self.scores[n] for n, _ in active if n in self.scores]
        if (
            steady
            and not overlap
            and len(rates) == self.target
            and min(rates) < 0.70 * median(rates)
            and now - self.last_launch > 1800
            and self.left > sum(rates) * 3600
            and launches > 4
            and free > RATE
            and cost + RATE * (self.left * self.target / sum(rates) + 900) / 3600
            < self.budget
        ):
            desired = self.target + 1
        if starting >= (12 if self.target == 24 else 8) or (
            self.last_launch and now - self.last_launch < 10
        ):
            desired = 0
        if now < self.cooldown:
            desired = 0
            self.reason = f"Recruitment cooldown · {int(self.cooldown - now)}s left"
        group_limit = min(self.target + (self.target // 3 if self.target in (12, 24) else 2), 32)
        if getattr(args, "sentence", False):
            group_limit = min(group_limit, getattr(args, "max_groups", args.candidates))
            desired = min(desired, group_limit)
            spares = min(spares, max(0, group_limit - self.target))
        start = max(self.started, now - 600)
        chars, rejected, delay, batches = self.sample(start, now)
        speed = chars / max(now - start, 1)
        stage_chars = db.execute(
            "select coalesce(sum(chars),0) from scale_uploads where at>=?",
            (self.stage,),
        ).fetchone()[0]
        status = {
            "asof": now,
            "target": self.target,
            "fixed": bool(self.fixed),
            "limit": limit,
            "active": len(active),
            "starting": starting,
            "provisional": sum(st=="active" and (p or 0)<80 for _,st,_,_,p in rows) if f.sentence else None,
            "start_limit": 12 if self.target == 24 else 8,
            "group_limit": group_limit,
            "pulls": {
                n: {
                    "state": p.state,
                    "progress": p.fraction,
                    "at": p.observed,
                    "slow": n in slow,
                    "idle": int(now - p.moved),
                }
                for n, p in self.pulls.items()
            },
            "spares": spares,
            "due": len(self.due),
            "reason": self.reason,
            "steady": int(now - self.since),
            "reserve": reserve,
            "free": free,
            "launches": None if launches == float("inf") else launches,
            "speed": speed,
            "seconds": int(now - start),
            "rejected": rejected,
            "delay": delay,
            "efficiency": stage_chars / max(cost - self.stage_cost, 1e-8),
            "stage_seconds": int(now - self.stage),
            "scores": self.scores,
        }
        db.execute(
            "insert or replace into meta values('adaptive',?)", (json.dumps(status),)
        )
        return desired
