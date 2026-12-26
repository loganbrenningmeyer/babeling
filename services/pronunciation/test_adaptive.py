import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import adaptive
import controller
import downloads
import watch
from fleet import Fleet
from prepare import schema


class ScalingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.args = SimpleNamespace(
            folder=self.root,
            slots=6,
            adaptive=True,
            max_launches=64,
            priority="low",
            candidates=26,
            budget=25,
            life=43200,
            url="https://test.invalid",
        )
        db = sqlite3.connect(self.root / "queue.db")
        schema(db)
        db.execute("insert into units values(1,'en','passage','hi')")
        db.execute(
            "insert into jobs(unit,voice,kind,size) values(1,'a','passage',12000000)"
        )
        db.execute("insert into meta values('budget','25')")
        db.commit()
        db.close()
        self.f = Fleet(self.root, self.root, 6)
        self.db = self.f.db
        self.addCleanup(self.db.close)
        self.now = time.time()
        self.a = adaptive.Adaptive(self.f, self.args, self.now)

    def fill(self, n):
        for i in range(n):
            name = str(i)
            if self.db.execute("select 1 from workers where id=?", (name,)).fetchone():
                continue
            self.f.register(name, "test")
            self.db.execute(
                "update workers set stage='active',session='s',passrate=100,wordrate=5 where id=?",
                (name,),
            )
            self.db.execute(
                "insert into charges values(?,?,null,0.127)", (name, self.now)
            )
            self.db.execute(
                "insert into meta values(?,?)", ("until:" + name, str(self.now + 7200))
            )
        self.update()

    def update(self, cost=1):
        with self.db:
            self.db.execute("update workers set seen=?", (self.now,))
            return self.a.update(self.f, self.args, self.now, cost, 40)

    def window(self, rate, delay=0.1, cost=2):
        for (worker,) in self.db.execute("select id from workers where stage='active'"):
            for i in range(10):
                self.db.execute(
                    "insert into scale_uploads values(?,?,?,?,?,?,?)",
                    (
                        self.now + i * 30 + 5,
                        worker,
                        rate * 30,
                        0,
                        delay,
                        f"{worker}-{i}",
                        "s",
                    ),
                )
        self.now += 300
        self.update(cost)

    def test_fixed_target_resists_regression_but_obeys_live_limit(self):
        self.args.fixed_target = True
        self.args.slots = 24
        self.a = adaptive.Adaptive(self.f, self.args, self.now)
        self.a.previous = (12, 1000, 2400000)
        self.fill(24)
        for _ in range(3):
            self.window(40)
            self.assertEqual(self.f.slots, 24)
        (self.root / "scale-limit").write_text("16")
        self.update()
        self.assertEqual(self.f.slots, 16)
        (self.root / "scale-limit").write_text("24")
        self.update()
        self.assertEqual(self.f.slots, 24)

    def test_concurrent_sentence_ceiling(self):
        self.args.sentence = self.args.fixed_target = True
        self.args.slots = self.args.candidates = 24
        self.a = adaptive.Adaptive(self.f, self.args, self.now)
        self.assertEqual(self.update(), 24)
        self.fill(24)
        self.window(20)
        status = json.loads(self.db.execute(
            "select value from meta where key='adaptive'"
        ).fetchone()[0])
        self.assertTrue(status["fixed"])
        self.assertEqual((status["target"], status["group_limit"], status["spares"]), (24, 24, 0))

    def test_sentence_quota_race(self):
        import os
        import threading

        self.args.sentence = True
        self.args.slots = self.args.candidates = 24
        self.args.budget = 5
        self.args.fixed_target = True
        self.a = adaptive.Adaptive(self.f, self.args, self.now)
        self.update(cost=0)
        usage = iter((48, 47, 48, 24, 24))
        starts = []

        def fake(path, body=None):
            if path == "quotas":
                return {"container_groups_quotas": {
                    "container_replicas_quota": 50, "container_replicas_used": next(usage)
                }}
            if path == controller.groups:
                self.assertTrue(body["name"].startswith("babel-sent-"))
                self.assertFalse(body["autostart_policy"])
                return {}
            if path.endswith("/start"):
                starts.append(path)
                return {}
            return {"current_state": {"status": "stopped"}, "priority": "low"}

        with (
            patch.dict(os.environ, BABELING_TTS_IMAGE="local"),
            patch.object(controller, "price", return_value=("test", .127)),
            patch.object(controller, "api", side_effect=fake),
        ):
            lock = threading.RLock()
            for _ in range(2):
                with self.assertRaises(controller.CapacityWait):
                    controller.launch(self.f, self.args, lock)
                self.assertFalse(starts)
                self.assertFalse(controller.open_groups(self.db))
            self.assertTrue(controller.launch(self.f, self.args, lock))
            self.assertEqual(len(starts), 1)
        with patch.object(controller, "api", return_value={}):
            with self.assertRaises(ValueError):
                controller.sentence_headroom()

    def test_steps_and_regression(self):
        self.fill(6)
        for i, goal in enumerate([8, 12, 16, 24]):
            self.window(90 + i)
            self.assertEqual(self.f.slots, goal)
            self.fill(goal)
        self.window(60)
        self.assertEqual(self.f.slots, 24)
        self.window(60)
        self.assertEqual(self.f.slots, 16)
        self.assertGreater(self.a.hold, self.now)

    def test_cost_latency_and_live_limit(self):
        self.fill(6)
        self.window(100, cost=24)
        self.assertEqual(self.f.slots, 6)
        self.window(100, delay=6)
        self.assertEqual(self.f.slots, 6)
        self.window(100)
        self.assertEqual(self.f.slots, 8)
        (self.root / "scale-limit").write_text("6")
        self.update()
        self.assertEqual(self.f.slots, 6)

    def test_qualification_and_stagger(self):
        self.fill(6)
        self.db.execute(
            "update meta set value=? where key='until:0'", (str(self.now + 850),)
        )
        self.assertEqual(self.update(), 7)
        self.f.register("replacement", "test")
        self.db.execute(
            "update workers set stage='qualified',passrate=95,wordrate=3 where id='replacement'"
        )
        self.f.tick(self.now)
        self.assertEqual(
            self.db.execute("select stage from workers where id='0'").fetchone()[0],
            "retired",
        )
        self.assertEqual(
            self.db.execute(
                "select stage from workers where id='replacement'"
            ).fetchone()[0],
            "active",
        )

    def test_reservations(self):
        groups = {}
        now = self.now
        for i in range(24):
            budget = 14 - adaptive.reserved(groups, now)
            life = adaptive.lifetime(
                43200, groups, now, budget * 3600 / 0.127, 24, 42 - i
            )
            self.assertGreaterEqual(life, 900)
            end = now + life + 180
            self.assertTrue(all(abs(end - e) >= 179 for e, _ in groups.values()))
            groups[i] = end, 0.127
            self.assertLessEqual(adaptive.reserved(groups, now), 14.000001)
        self.assertLess(adaptive.lifetime(43200, groups, now, 900, 24, 1), 900)

    def test_watcher_and_scheduler(self):
        import threading

        self.fill(6)

        def end(_):
            (self.root / "STOP").touch()

        with (
            patch.object(controller, "api", side_effect=AssertionError),
            patch("time.sleep", side_effect=end),
        ):
            controller.schedule(self.f, self.args, threading.RLock())
        status = json.loads(
            self.db.execute("select value from meta where key='adaptive'").fetchone()[0]
        )
        self.assertEqual(status["limit"], 24)
        self.assertEqual(status["target"], 6)
        view = watch.snapshot(SimpleNamespace(folder=self.root, detail=False))
        for width in [55, 112]:
            self.assertIn("CEILING", str(list(view.layout(width))))

    def test_funded_launch_and_stop_before_start(self):
        import os
        import threading

        self.fill(6)
        self.args.slots = 8
        starts = []

        def fake(path, body=None):
            if path == controller.groups:
                self.assertFalse(body["autostart_policy"])
                self.assertEqual(body["replicas"], 1)
                return {}
            if path.endswith("/start"):
                starts.append(path)
                return {}
            return {"current_state": {"status": "stopped"}, "priority": "low"}

        with (
            patch.dict(os.environ, BABELING_TTS_IMAGE="local"),
            patch.object(controller, "price", return_value=("test", 0.127)),
            patch.object(controller, "api", side_effect=fake),
        ):
            lock = threading.RLock()
            self.assertTrue(controller.launch(self.f, self.args, lock))
            self.assertEqual(len(starts), 1)
            self.assertLessEqual(
                controller.spent(self.db)
                + adaptive.reserved(adaptive.reservations(self.db), time.time()),
                25,
            )
            (self.root / "STOP").touch()
            self.assertFalse(controller.launch(self.f, self.args, lock))
            self.assertEqual(len(starts), 1)
            self.args.budget = 0.01
            self.assertFalse(controller.launch(self.f, self.args, lock))
            self.assertEqual(len(starts), 1)

    def test_download_timeout(self):
        item = {"id": "node", "state": "downloading", "pulling_progress": 0.13}
        sample = None
        for t in range(0, 361, 30):
            sample = downloads.observe(sample, item, t)
        self.assertEqual(sample.timeout(600, 360), "stalled pull")
        self.assertIsNone(sample.timeout(600, 500))
        other = downloads.observe(sample, dict(item, id="new"), 390)
        self.assertIsNone(other.timeout(630, 390))
        for t in range(390, 750, 30):
            sample = downloads.observe(
                sample, dict(item, pulling_progress=0.85 + (t - 390) / 3000), t
            )
        self.assertIsNone(sample.timeout(1900, 720))
        self.assertEqual(sample.timeout(2700, 720), "startup timeout")

    def test_parallel_downloads(self):
        self.fill(6)
        self.db.execute(
            "update workers set stage='launch',seen=? where id in ('0','1')",
            (self.now - 700,),
        )
        for name in ("0", "1"):
            self.a.pulls[name] = downloads.Pull(
                name, "downloading", 0.12, self.now, 0.12, self.now
            )
        self.assertEqual(self.a.update(self.f, self.args, self.now, 1, 38), 8)
        self.assertEqual(self.f.slots, 6)
        self.assertEqual(self.a.update(self.f, self.args, self.now, 1, 4), 6)
        self.assertEqual(self.a.update(self.f, self.args, self.now, 24.99, 38), 6)
        self.db.commit()
        view = watch.snapshot(SimpleNamespace(folder=self.root, detail=False))
        self.assertIn("12.0%", str(list(view.layout(112))))

    def test_stale_download_poll(self):
        import threading

        self.f.register("new", "test")

        def fetch(name):
            self.db.execute("update workers set stage='loading' where id=?", (name,))
            return {
                "instances": [
                    {"id": name, "state": "downloading", "pulling_progress": 0.12}
                ]
            }

        downloads.poll(self.f, threading.RLock(), fetch)
        self.assertFalse(self.a.pulls)

    def test_twelve_initial_target(self):
        self.args.slots = 12
        self.a = adaptive.Adaptive(self.f, self.args, self.now)
        self.fill(12)
        self.db.execute(
            "update workers set stage='launch' where cast(id as integer)>=4"
        )
        self.assertEqual(self.update(), 0)  # eight already starting
        self.db.execute("update workers set stage='active' where id='4'")
        self.assertEqual(self.update(), 16)
        self.assertEqual(self.f.slots, 12)

    def test_fast_probe(self):
        self.f.register("fast", "test")

        def send(path, **fields):
            return self.f.handle("fast", "test", "session", path, fields)

        send("event", event="start")
        tests = send("input")["batches"]
        self.assertEqual([t["id"] for t in tests], ["p00", "p01", "w0"])
        for t in tests:
            send(
                "event",
                event="batch",
                test=t["id"],
                keys=[x[:2] for x in t["items"]],
                seconds=3,
                bad=[False] * len(t["items"]),
            )
        self.f.tick(time.time())
        self.assertIn("items", send("next"))
        self.f.register("slow", "test")
        self.f.handle("slow", "test", "s", "event", {"event": "start"})
        t = self.f.handle("slow", "test", "s", "input", {})["batches"][0]
        self.f.handle(
            "slow",
            "test",
            "s",
            "event",
            {
                "event": "batch",
                "test": t["id"],
                "keys": [x[:2] for x in t["items"]],
                "seconds": 85,
                "bad": [False] * len(t["items"]),
            },
        )
        self.assertTrue(self.f.handle("slow", "test", "s", "next", {})["stop"])

    def test_twenty_four_and_cooldown(self):
        self.args.slots = 24
        self.args.budget = 30
        self.a = adaptive.Adaptive(self.f, self.args, self.now)
        self.fill(12)

        def poll():
            return self.a.update(self.f, self.args, self.now, 1, float("inf"))

        self.assertEqual(poll(), 32)
        for _ in range(5):
            self.a.failed_start(self.now)
        self.assertEqual(poll(), 0)
        self.now += 601
        self.assertEqual(poll(), 32)
        for i in range(12):
            self.f.register("boot" + str(i), "test")
        self.assertEqual(poll(), 0)
        state = json.loads(
            self.db.execute("select value from meta where key='adaptive'").fetchone()[0]
        )
        self.assertIsNone(state["launches"])
        self.assertEqual(state["start_limit"], 12)

    def test_credit(self):
        import wait_cost

        events = [
            (1, "Instance Allocated"),
            (10, "Instance Downloading"),
            (200, "Instance Running"),
        ]
        self.assertEqual(wait_cost.confirmed(events, 0, 300), 130)
        self.assertEqual(wait_cost.confirmed(events[:2], 0, 300), 0)
        self.assertEqual(
            wait_cost.confirmed(events + [(70, "Instance Stopped")], 0, 300), 0
        )
        self.db.execute("insert into charges values('a',0,300,0.127)")
        for _ in range(2):
            wait_cost.save(self.db, {"a": 130})
        self.assertAlmostEqual(controller.spent(self.db), 170 * 0.127 / 3600)

    def test_sentence_retest_and_cooldown(self):
        self.f.sentence=True
        def probe(n,speed,bad=False):
            for t in self.f.probe_plan(self.db.execute("select * from workers where id=?",(n,)).fetchone()).values():
                items=t["items"]
                secs=sum(len(x[3]) for x in items)/speed if t["kind"]=="passage" else 2
                self.f.handle(n,"test","s","event",dict(event="batch",test=t["id"],
                    keys=[x[:2] for x in items],seconds=secs,bad=[bad]*len(items)))
            return self.db.execute("select stage from workers where id=?",(n,)).fetchone()[0]
        for i in range(7):
            n=str(i)
            self.f.register(n,"test")
            self.f.handle(n,"test","s","event",{"event":"start"})
            self.f.handle(n,"test","s","input",{})
        for i in range(5):
            self.assertEqual(probe(str(i),40),"retired")
        self.update()
        self.assertEqual(self.a.misses,0)
        self.assertEqual(self.a.cooldown,0)
        self.assertEqual(probe("5",60),"recheck")
        self.assertTrue(self.f.handle("5","test","s","next",{})["recheck"])
        self.assertEqual(probe("5",70),"qualified")
        self.assertEqual(probe("6",90,True),"retired")
        self.update()
        self.assertEqual(self.a.misses,1)

    def test_transfer_same_lease(self):
        self.fill(6)
        first = self.f.handle("0", "test", "s", "next", {})
        self.db.commit()
        self.assertIn("items", first)
        second = Fleet(self.root, self.root, 6)
        self.addCleanup(second.db.close)
        adaptive.Adaptive(second, self.args, self.now)
        self.assertEqual(second.handle("0", "test", "s", "next", {}), first)
        self.assertEqual(
            second.db.execute("select count(*) from leases").fetchone()[0], 1
        )
