import base64
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import soundfile as sf

import worker
from controller import serve
from fleet import Fleet, clip, verify
from prepare import schema


def sound(seconds=1):
    x = 0.1 * np.sin(np.arange(int(seconds * 24000)) * 0.1)
    buf = io.BytesIO()
    sf.write(buf, x, 24000, format="WAV")
    return buf.getvalue()


class TestFleet(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        db = sqlite3.connect(self.root / "queue.db")
        schema(db)
        db.execute("insert into units values(1,'en','passage','Hello world')")
        db.execute(
            "insert into jobs(unit,voice,kind,size) values(1,'enGBm4-m1','passage',11)"
        )
        db.commit()
        db.close()
        self.f = Fleet(self.root, self.root, 1)
        self.db = self.f.db
        self.addCleanup(self.db.close)
        self.f.register("test", "token")

    def call(self, path, x, session="session"):
        with self.db:
            return self.f.handle("test", "token", session, path, x)

    def qualify(self, session="session", speed=120):
        self.call("event", dict(event="start"), session)
        for t, j in self.f.tests.items():
            self.call(
                "event",
                dict(
                    event="batch",
                    test=t,
                    keys=[x[:2] for x in j["items"]],
                    seconds=sum(len(i[3]) for i in j["items"]) / speed
                    if t.startswith("p")
                    else 5,
                    bad=[False] * len(j["items"]),
                ),
                session,
            )
        with self.db:
            self.f.tick(time.time())

    def state(self):
        return self.db.execute("select * from jobs").fetchone()

    def test_late_challengers(self):
        self.f.slots = 6
        for i in range(12):
            self.f.register(str(i), "token")
            self.db.execute(
                "update workers set stage='qualified',passrate=?,wordrate=5 where id=?",
                (90 + i, str(i)),
            )
            self.f.tick(time.time())
            self.assertEqual(
                {r[0] for r in self.db.execute("select id from workers where stage='active'")},
                {str(n) for n in range(max(0, i-5), i+1)},
            )

    def test_finish_before_replacement(self):
        self.qualify()
        j = self.call("next", {})
        self.f.register("late", "token")
        self.db.execute(
            "update workers set stage='qualified',passrate=200,wordrate=15 where id='late'"
        )
        self.f.tick(time.time())
        self.assertIn("wait", self.call("next", {}))
        key = j["items"][0][:2]
        self.call("event", dict(event="batch", test=j["id"], keys=[key], seconds=1, bad=[True]))
        self.call("audio", dict(test=j["id"], clips=[key+[base64.b64encode(sound(.16)).decode()]]))
        self.call("event", dict(event="uploaded", test=j["id"]))
        self.f.tick(time.time())
        self.assertTrue(self.call("next", {})["stop"])
        self.assertEqual(self.db.execute("select id from workers where stage='active'").fetchone()[0], "late")
        self.assertIn("truncated", self.db.execute("select reason from failures").fetchone()[0])
        self.assertEqual(self.state()["attempt"], 1)

    def test_spoken_forms(self):
        from spoken import prompt
        for lang, token, voice, expected in [
            ("en", "D", "enGBm4-m1", "dee."), ("en", "I", "enUS", "I."),
            ("fr", "à", "frFR", "à."), ("es", "y", "esMX", "y."),
            ("it", "è", "itIT", "è."), ("de", "Z", "deDE", "zett."),
            ("en", "Z", "enGB", "zed."), ("en", "Z", "enUS", "zee."),
            ("it", "½", "itIT", "un mezzo."), ("en", "Hello", "enUS", "Hello"),
        ]:
            self.assertEqual(prompt(lang, "word", token, voice, 0), expected)
        self.assertEqual(prompt("en", "passage", "D", "enGB", 0), "D")

    def test_letter_retry(self):
        self.db.execute("update units set kind='word', text='D'")
        self.db.execute("update jobs set kind='word', size=1")
        self.qualify()
        for form in ("dee.", "dee!", "«dee»."):
            self.assertEqual(self.call("next", {})["items"][0][-1], form)
            self.upload(sound(.16))
        self.assertEqual(self.state()["state"], "quarantine")
        self.assertEqual(self.db.execute("select text from units").fetchone()[0], "D")

    def test_spanish_heading_retry(self):
        from spoken import prompt
        for text, expanded in [("II", "dos."), ("XXIII.", "veintitrés."),
                               ("XXXVII", "treinta y siete."), ("Parte IV", "Parte IV")]:
            self.assertEqual(prompt("es", "passage", text, "esESm12-v1", 0), text)
            self.assertEqual(prompt("es", "passage", text, "esESm12-v1", 1), expanded)
            self.assertEqual(prompt("es", "passage", text, "esMXm-v1", 1), text)

    def test_short_spanish_passage(self):
        self.qualify()
        self.db.execute("update units set lang='es', text='¿Cómo diablos…?'")
        self.db.execute("update jobs set voice='esESm12-v1'")
        for attempt in range(3):
            job = self.call("next", {})
            self.assertEqual(job["items"], [
                ["esESm12-v1", "1", "esESm12-v1w", "¿Cómo diablos…?"]
            ])
            self.assertEqual(job["split"], attempt == 2)
            self.upload(sound(.16 if attempt < 2 else 1))
        self.assertEqual(self.state()["state"], "accepted")
        self.assertEqual(self.state()["voice"], "esESm12-v1")

    def test_restart(self):
        self.qualify()
        first = self.call("next", {})
        self.assertEqual(first, self.call("next", {}))
        self.call("event", dict(event="start"), "next")
        self.assertIn("wait", self.call("next", {}, "next"))
        with self.assertRaises(PermissionError):
            self.call("next", {})
        self.qualify("next")
        second = self.call("next", {}, "next")
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(first["items"], second["items"])

    def test_slow(self):
        self.qualify(speed=25)
        self.assertTrue(self.call("next", {})["stop"])

    def test_lease_expiry(self):
        self.qualify()
        first = self.call("next", {})
        with self.db:
            self.f.expire(time.time() + 721)
        self.assertNotEqual(first["id"], self.call("next", {})["id"])

    def upload(self, raw):
        j = self.call("next", {})
        x = dict(
            test=j["id"],
            event="batch",
            bad=[False],
            keys=[j["items"][0][:2]],
            seconds=0.2,
        )
        self.call("event", x)
        packet = dict(
            test=j["id"], clips=[x["keys"][0] + [base64.b64encode(raw).decode()]]
        )
        self.call("audio", packet)
        self.call("audio", packet)
        self.call("event", dict(test=j["id"], event="uploaded"))
        return j["seed"]

    def test_retry_and_repair(self):
        self.qualify()
        a = self.upload(sound(0.16))
        b = self.upload(sound())
        self.assertNotEqual(a, b)
        self.assertEqual(self.state()["state"], "accepted")
        verify(self.db, self.root)
        self.assertEqual(self.state()["attempt"], 1)
        clip(self.root, self.state()["sha"]).unlink()
        verify(self.db, self.root)
        self.assertEqual(self.state()["state"], "pending")

    def test_quarantine(self):
        self.qualify()
        for _ in range(3):
            self.upload(sound(0.16))
        self.assertEqual(self.state()["state"], "quarantine")

    def test_adaptive_upload_replay(self):
        from adaptive import Adaptive
        from types import SimpleNamespace

        Adaptive(self.f, SimpleNamespace(folder=self.root), time.time())
        self.qualify()
        self.upload(sound(0.16))
        self.upload(sound())
        # upload() sends every packet twice, including the rejected attempt.
        self.assertEqual(tuple(self.db.execute(
            "select count(*),sum(chars),sum(rejected) from scale_uploads"
        ).fetchone()), (2, 11, 1))
        verify(self.db, self.root)
        self.assertEqual(self.state()["state"], "accepted")

    def test_http_worker(self):
        self.simulate(1)

    def test_rehearsal_copy(self):
        from prepare import default

        src = sqlite3.connect(
            (default.parent / "audio-first-rehearsal/queue.db").as_uri() + "?mode=ro",
            uri=True,
        )
        src.backup(self.db)
        src.close()
        self.db.execute("delete from workers")
        self.db.execute(
            "update jobs set state='pending',attempt=0,lease=null,sha=null,reason=null"
        )
        self.db.commit()
        self.f.register("test", "token")
        self.simulate(85)
        self.assertEqual(
            self.db.execute("select sum(attempt) from jobs").fetchone()[0], 2
        )
        verify(self.db, self.root)
        self.assertEqual(
            self.db.execute(
                "select count(*) from jobs where state='accepted'"
            ).fetchone()[0],
            85,
        )

    def simulate(self, total):
        # Exercise the real worker, HTTPS payloads over loopback, fake only the GPU.
        server = serve(self.f, 0, threading.RLock())
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = "http://127.0.0.1:" + str(server.server_port)
        qwen = MagicMock()
        torch = MagicMock()
        torch.cuda.OutOfMemoryError = MemoryError
        model = qwen.Qwen3TTSModel.from_pretrained.return_value

        def generate(text, **kw):
            time.sleep(.002)  # keep simulated timings above worker rounding precision
            waves = []
            for t in text:
                n = (
                    3840
                    if t.startswith("Della se deslizó") and t.endswith("él.")
                    else max(24000, len(t) * 720)
                )
                waves.append(np.sin(np.arange(n) * 0.1) * 0.1)
            return waves, 24000

        model.generate_voice_clone.side_effect = generate
        torch.cuda.get_device_name.return_value = "test"
        torch.__version__ = "test"
        torch.cuda.max_memory_allocated.return_value = 0
        torch.cuda.max_memory_reserved.return_value = 0
        original = worker.request

        def send(route, x):
            if route == "next":
                with self.db:
                    self.f.tick(time.time())
                if (
                    self.db.execute(
                        "select count(*) from jobs where state='accepted'"
                    ).fetchone()[0]
                    == total
                ):
                    raise SystemExit(0)
                if self.db.execute(
                    "select 1 from jobs where state='quarantine'"
                ).fetchone():
                    raise AssertionError("Unexpected quarantine")
            return original(route, x)

        with (
            patch.dict(sys.modules, torch=torch, qwen_tts=qwen),
            patch.dict(os.environ, URL=url, AUTH="token", SECONDS_LIMIT="500"),
            patch.multiple(
                worker,
                name="test",
                suite="fleet",
                request=send,
                weights=lambda: "fake",
                telemetry=lambda: {},
            ),
            patch.object(worker.signal, "alarm"),
            patch("builtins.print"),
            self.assertRaises(SystemExit) as exit,
        ):
            worker.run()
        self.assertEqual(exit.exception.code, 0)
        self.assertEqual(self.state()["state"], "accepted")

    def test_sweep_replay(self):
        from prepare import pilot

        log = (pilot / "optimize/adaptive/events.jsonl").read_text().splitlines()
        for n in "abcdef":
            self.f.register(n, "test")
        self.f.slots = 2
        for line in log:
            x = json.loads(line)
            if x["event"] not in ("batch", "start") or x.get("test", "").startswith(
                "hold"
            ):
                continue
            name = x["name"]
            if x["event"] == "batch":
                x["test"] = (
                    x["test"]
                    .replace("probe_", "p")
                    .replace("word_", "w")
                    .replace("_", "")
                )
            with self.db:
                self.f.handle(
                    name,
                    "test",
                    name + str(x["elapsed"]) if x["event"] == "start" else name + "0.0",
                    "event",
                    x,
                )
        self.f.tick(time.time())
        self.f.tick(time.time() + 241)
        self.assertEqual(
            {
                r[0]
                for r in self.db.execute("select id from workers where stage='active'")
            },
            {"d", "e"},
        )

    def test_refill_before_qualification(self):
        from types import SimpleNamespace
        import controller

        self.f.retire("test")
        self.f.slots = 6
        args = SimpleNamespace(budget=20, candidates=12, slots=6, max_launches=64,
                               folder=self.root)
        launched = []
        def deploy(f, args, lock):
            name = str(len(launched))
            launched.append(name)
            f.register(name, "token")
            return True

        ticks = iter(range(1, 16))

        def cycle(seconds):
            tick = next(ticks)
            if tick == 12:
                # Eleven starting candidates still leave a recruitment slot.
                self.f.retire("0")
            elif tick == 13:
                self.assertEqual(len(launched), 13)
                self.f.retire("1")
                self.db.execute(
                    "update workers set stage='active',passrate=90,wordrate=5 "
                    "where cast(id as integer) between 2 and 7"
                )
            elif tick == 14:
                # No further launches despite the open candidate slot.
                (self.root / "STOP").touch()

        def opened(db):
            return list(db.execute("select id from workers where stage!='retired'"))

        with patch.object(controller, "open_groups", opened), patch.object(
            controller, "launch", deploy
        ), patch("time.sleep", side_effect=cycle):
            controller.schedule(self.f, args, threading.RLock())
        self.assertEqual(len(launched), 13)

    def test_maintenance(self):
        from types import SimpleNamespace
        import controller

        args = SimpleNamespace(folder=self.root, slots=1, candidates=2, max_launches=5, budget=1)
        self.qualify()
        launches = []
        ticks = iter(range(6))

        def deploy(f, args, lock):
            n = str(len(launches))
            launches.append(n)
            f.register(n, "token")
            return True

        def cycle(seconds):
            tick = next(ticks)
            if tick == 0:
                self.assertTrue(args.maintenance)
                self.f.retire("test")
            elif tick == 2:
                self.assertEqual(launches, ["0"])
                self.f.retire("0")
            elif tick == 4:
                (self.root / "STOP").touch()

        with patch.object(controller, "launch", deploy), patch("time.sleep", side_effect=cycle):
            controller.schedule(self.f, args, threading.RLock())
        self.assertEqual(launches, ["0", "1"])

    def test_confirm_interruption(self):
        import controller

        self.qualify()
        self.call("next", {})
        lock = threading.RLock()
        now = time.time() + 190
        running = dict(current_state=dict(status="running"))
        restarting = dict(instances=[dict(state="downloading", ready=False, started=False)])
        with patch.object(controller, "api", side_effect=[running, dict(instances=[])]):
            controller.check_interruptions(self.f, lock, now)
        self.assertEqual(self.state()["state"], "leased")
        with patch.object(controller, "api", side_effect=[running, restarting]):
            controller.check_interruptions(self.f, lock, now)
        self.assertEqual(self.state()["state"], "pending")
        self.assertEqual(self.state()["attempt"], 0)
        with self.assertRaises(PermissionError):
            self.call("next", {})
        self.qualify("replacement")
        self.assertIn("items", self.call("next", {}, "replacement"))

    def test_scheduler(self):
        from types import SimpleNamespace

        import controller

        self.f.retire("test")
        args = SimpleNamespace(
            budget=1,
            life=3600,
            candidates=1,
            slots=1,
            max_launches=2,
            folder=self.root,
            url="https://test.invalid",
        )
        states = {}

        def fake(path, body=None):
            if path == "gpu-classes":
                return dict(
                    items=[
                        dict(
                            name="RTX 3090 (24 GB)",
                            id="3090",
                            prices=[dict(price=".09", priority="batch")],
                        )
                    ]
                )
            if path == controller.groups:
                states[body["name"]] = "stopped"
                return {}
            name = path.split("/")[3]
            if path.endswith("/start"):
                states[name] = "running"
                self.f.retire(name)
            if path.endswith("/stop"):
                states[name] = "stopped"
            return dict(current_state=dict(status=states[name]))

        with (
            patch.dict(os.environ, BABELING_TTS_IMAGE="example"),
            patch.object(controller, "api", fake),
            patch("time.sleep"),
        ):
            controller.schedule(self.f, args, threading.RLock())
            controller.drain(self.db)
        self.assertEqual(len(states), 2)
        self.assertFalse(controller.open_groups(self.db))
