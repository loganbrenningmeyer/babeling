import base64
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import arabic as ar
from fleet import Fleet, verify
from test_fleet import sound


class ArabicTest(unittest.TestCase):
    def setUp(self):
        refs = patch.object(
            ar, "references", return_value={ar.STUDIO: "bundled", ar.OMAR: "fixture"}
        )
        refs.start()
        self.addCleanup(refs.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)

        def suffix(i):
            return chr(0x621 + i // 12) + chr(0x621 + i % 12)

        self.rows = [
            {
                "book": "a",
                "page": 1,
                "paragraph": 0,
                "id": i,
                "src": "read " + str(i),
                "ar": "كتب" + suffix(i) + " " + "الكتاب " * 9,
            }
            for i in range(60)
        ]
        for i in range(110):
            self.rows.append(
                dict(
                    book="a",
                    page=1,
                    paragraph=0,
                    id=60 + i,
                    src=str(i),
                    ar=f"مِن{suffix(i)} مدينتهم{suffix(i)}",
                )
            )
        self.cache = {ar.key(r): r["ar"].replace("كتب", "كَتَبَ") for r in self.rows}

    def test_coverage(self):
        plan = self.out / "full"
        plan.mkdir()
        row = {
            "book": "a",
            "page": 1,
            "targets": ["ar"],
            "paragraphs": [
                {"par_id": 1, "sentences": [{"sent_id": 7, "source": "Read"}]}
            ],
        }
        data = ar.encode(row)
        (plan / "plan.jsonl").write_bytes(data)
        ar.save(plan / "manifest.json", {"sha256": ar.digest(data)})
        self.assertTrue(ar.scan(self.out, ["a"])[1])
        edition = self.out / "editions/a/pages/00001/ar.json"
        edition.parent.mkdir(parents=True)
        ar.save(
            edition,
            {
                "paragraphs": [
                    {"par_id": 1, "sentences": [{"sent_id": 0, "target": "قرأ"}]}
                ]
            },
        )
        with self.assertRaises(ValueError):
            ar.scan(self.out, ["a"])

    def test_retry_only_invalid(self):
        api = MagicMock()
        api.files.create.return_value.id = "file"
        api.batches.create.return_value.id = "batch"
        rows = self.rows[:2]
        with patch.dict("sys.modules", {"openai": MagicMock(OpenAI=lambda **kw: api)}):
            ar.luna("plan", self.out, rows)
            req = ar.read(self.out / "requests.jsonl")
            self.assertEqual(
                json.loads(req["body"]["input"])["0"]["source"], rows[0]["src"]
            )
            ar.luna("submit", self.out, rows)
            with self.assertRaises(ValueError):
                ar.luna("submit", self.out, rows)
            api.batches.create.assert_called_once()
            job = api.batches.retrieve.return_value
            job.status, job.input_file_id, job.id, job.error_file_id = (
                "completed",
                "file",
                "batch",
                None,
            )
            result = {"0": self.cache[ar.key(rows[0])], "1": "تَغْيِير"}
            body = {
                "status": "completed",
                "output": [
                    {"content": [{"type": "output_text", "text": json.dumps(result)}]}
                ],
            }
            api.files.content.return_value.text = json.dumps(
                {"custom_id": req["custom_id"], "response": {"body": body}}
            )
            ar.luna("collect", self.out, rows)
            ar.luna("plan", self.out, rows)
            retry = ar.read(self.out / "requests.jsonl")
            self.assertEqual(
                json.loads(retry["body"]["input"]),
                {"0": {"source": rows[1]["src"], "Arabic": rows[1]["ar"]}},
            )

    def test_numeric_offsets_and_spoken_limit(self):
        text = "مِنَ " * 20 + "175,000 فِرَنْكٍ وَ50 000 فِرَنْكٍ 4½ 11:15 221B ١٨٨٣"
        spans = list(ar.units(text))
        words = [text[a:b] for kind, a, b in spans if kind == "word"]
        self.assertEqual(
            words[-8:],
            ["175,000", "فِرَنْكٍ", "وَ50 000", "فِرَنْكٍ", "4½", "11:15", "221B", "١٨٨٣"],
        )
        pieces = [text[a:b] for kind, a, b in spans if kind == "passage"]
        self.assertEqual(" ".join(pieces), text)
        self.assertTrue(all(len(ar.spoken(t)) <= 120 for t in pieces))
        self.assertEqual(ar.spoken("١٨٨٣"), ar.spoken("1883"))
        self.assertEqual(ar.spoken("50 000"), ar.spoken("50,000"))
        self.assertEqual(ar.spoken("السَّاعَة 7"), "السَّاعَة السَّابِعَة")
        self.assertNotRegex(ar.spoken(text), r"\d")

    def test_numeric_hold(self):
        extra = dict(book="a", page=1, paragraph=0, id=888, src="seven", ar="7 وَ٢٠")
        self.cache[ar.key(extra)] = extra["ar"]
        ar.prepare(self.out, self.rows + [extra], self.cache)
        with sqlite3.connect(self.out / "full/queue.db") as db:
            self.assertEqual(
                db.execute(
                    "select count(*) from jobs where reason='numeric reading required'"
                ).fetchone()[0],
                6,
            )
        self.assertIn("word|وَ٢٠", ar.read(self.out / "numeric-review.json"))
        ar.save(self.out / "numeric-forms.json", {"word|7": "سَبْعَة"})
        with self.assertRaises(ValueError):
            ar.prepare(self.out, self.rows + [extra], self.cache)

    def test_preparation_and_receipts(self):
        ar.prepare(self.out, self.rows, self.cache)
        ar.prepare(self.out, self.rows, self.cache)
        f = Fleet(self.out / "rehearsal", self.out)
        self.addCleanup(f.db.close)
        self.assertTrue(f.arabic)
        self.assertEqual(
            f.db.execute("select count(*) from jobs").fetchone()[0], ar.REHEARSAL_COUNT
        )
        f.register("worker", "token")

        def send(route, **payload):
            with f.db:
                return f.handle("worker", "token", "session", route, payload)

        send("event", event="start")
        for test in send("input")["batches"]:
            send(
                "event",
                event="batch",
                test=test["id"],
                seconds=1,
                keys=[i[:2] for i in test["items"]],
                bad=[False] * len(test["items"]),
            )
        f.tick(time.time())
        job = send("next")
        items = job["items"]
        self.assertIn(items[0][0], ar.VOICES)
        self.assertEqual(len({i[0] for i in items}), 1)
        send(
            "event",
            event="batch",
            test=job["id"],
            seconds=1,
            keys=[i[:2] for i in items],
            bad=[False] * len(items),
        )
        import io

        import soundfile as sf

        x, sr = sf.read(io.BytesIO(sound(2)))
        x[-960:] = 0
        buf = io.BytesIO()
        sf.write(buf, x, sr, format="WAV")
        send(
            "audio",
            test=job["id"],
            clips=[[*i[:2], base64.b64encode(buf.getvalue()).decode()] for i in items],
        )
        send("event", event="uploaded", test=job["id"])
        verify(f.db, self.out)
        self.assertEqual(
            f.db.execute("select count(*) from jobs where state='accepted'").fetchone()[
                0
            ],
            len(items),
        )
        db = sqlite3.connect(self.out / "full/queue.db")
        self.addCleanup(db.close)
        self.assertFalse(
            db.execute("select 1 from jobs where state!='pending'").fetchone()
        )
        self.assertEqual(
            db.execute(
                "select count(*) from occurrences join units on units.id=unit where text='الكتاب'"
            ).fetchone()[0],
            540,
        )
        self.cache[ar.key(self.rows[0])] = self.rows[0]["ar"].replace("كتب", "كُتُبٌ")
        with self.assertRaises(ValueError):
            ar.prepare(self.out, self.rows, self.cache)

    def test_full_gate_and_listening_page(self):
        import os
        import sys

        import controller
        from fleet import checked, clip, save

        ar.prepare(self.out, self.rows, self.cache)
        ar.save(self.out / "snapshot.json", self.rows)
        ar.save(self.out / "readings.json", self.cache)
        image = "private/arabic@sha256:" + "a" * 64
        argv = [
            "controller.py",
            "--arabic",
            "--store",
            str(self.out),
            "--folder",
            str(self.out / "full"),
            "--url",
            "https://example.org",
        ]
        with (
            patch.object(ar, "OUT", self.out),
            patch.object(ar, "scan", return_value=(self.rows, [])),
            patch.object(ar, "roster", return_value=["a"]),
            patch.object(sys, "argv", argv),
            patch.dict(
                os.environ, {"SALADCLOUD_API_KEY": "mock", "BABELING_TTS_IMAGE": image}
            ),
        ):
            with self.assertRaises(SystemExit):
                controller.main()
            db = sqlite3.connect(self.out / "rehearsal/queue.db")
            raw = checked(sound(1), "word", "كَتَبَ")[1]
            sha = ar.digest(raw)
            save(clip(self.out, sha), raw)
            db.execute("update jobs set state='accepted',sha=?", (sha,))
            db.executemany(
                "insert into meta values(?,?)",
                [("store", str(self.out.resolve())), ("image", image)],
            )
            db.commit()
            db.close()
            ar.review()
            self.assertEqual(
                (self.out / "rehearsal/listen.html")
                .read_text()
                .count("data:audio/wav;base64,"),
                ar.REHEARSAL_COUNT,
            )
            import arabic_qc as qc

            folder = self.out / "rehearsal"
            with self.assertRaisesRegex(ValueError, "QC"):
                controller.main()
            qc.prepare(folder)
            cache = folder / "qc/semantic"
            cache.mkdir()
            from arabic_semantic import triage

            rows = qc.snapshot(folder)[1]
            transcripts = {sha: [""]}
            for name in ("asr", "base"):
                ar.save(cache / (name + ".json"), transcripts)
            ar.save(cache / "plan.json", triage(rows, transcripts, transcripts))
            evaluation = qc.evaluate(folder)
            with self.assertRaises(ValueError):
                qc.manifest(folder, evaluation, {})
            decisions = {h["token"]: "original" for h in evaluation[2]}
            ar.save(
                folder / "qc/release.json", qc.manifest(folder, evaluation, decisions)
            )
            controller.main()
            save(clip(self.out, sha), b"bad")
            with self.assertRaises(ValueError):
                controller.main()


class PairedTimingTest(unittest.TestCase):
    def test_ending_headroom_and_retry(self):
        from arabic_policy import OMAR, STUDIO, timing

        text = "الذّاتِ لا يَعْرِفُ الرَّحْمَةَ."
        for voice in (STUDIO, OMAR):
            self.assertEqual(timing(text, "passage", voice, 886, "x" * 97)[0], text)
            self.assertEqual(timing("سُوقٍ", "word", voice, 886, "x" * 97)[0], "سُوقٍ. ")

        def lengths(t, v):
            return [timing(t, "word", v, 886, "x" * 97, i)[1] for i in range(3)]

        self.assertEqual(lengths("سُوقٍ", STUDIO), [82, 92, 101])
        self.assertEqual(lengths("سُوقٍ", OMAR), [63, 73, 82])
        self.assertEqual(lengths("التَّفَاخُرِ", OMAR), lengths("التَّفَاخُرِ", STUDIO))

    def test_strong_endpoint_through_quarantine(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            db = sqlite3.connect(folder / "queue.db")
            ar.schema(db)
            db.execute("insert into meta values('engine','silma-v1')")
            db.execute("insert into units values(1,'ar','word','سُوقٍ')")
            db.execute(
                "insert into jobs(unit,voice,kind,size) values(1,?,'word',5)",
                (ar.STUDIO,),
            )
            db.commit()
            db.close()
            with patch.object(ar, "probes", return_value=({"refs": {}}, {})):
                f = Fleet(folder, folder)
            self.addCleanup(f.db.close)
            f.register("w", "token")
            f.db.execute("update workers set session='x',stage='active'")
            for attempt in range(3):
                job = f.handle("w", "token", "x", "next", {})
                self.assertEqual(job["attempt"], attempt)
                clip = [*job["items"][0][:2], base64.b64encode(sound()).decode()]
                self.assertEqual(f.receive(job, {"bad": [False]}, [clip]), (0, 1))
                f.handle(
                    "w", "token", "x", "event", {"event": "uploaded", "test": job["id"]}
                )
            row = f.db.execute("select state,attempt,reason from jobs").fetchone()
            self.assertEqual(tuple(row), ("quarantine", 3, "strong endpoint"))
