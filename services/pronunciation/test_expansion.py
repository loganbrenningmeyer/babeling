import base64
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import controller
import expansion as ex
import worker
from fleet import Fleet, checked, clip, save
from test_fleet import sound


class ExpansionTest(unittest.TestCase):
    def setUp(self):
        image = patch.object(ex, "worker_image", return_value=ex.IMAGE)
        image.start()
        self.addCleanup(image.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        location = patch.object(ex, "OUT", Path(tmp.name).resolve())
        location.start()
        self.addCleanup(location.stop)
        refs = patch.object(
            ex,
            "references",
            side_effect=lambda lang: {
                v: ["wav", "prompt", ex.LANG[lang]] for v in ex.PAIRS[lang]
            },
        )
        refs.start()
        self.addCleanup(refs.stop)

    def fixtures(self, lang):
        return [
            dict(
                book="book",
                page=i,
                paragraph=1,
                id=1,
                **{
                    lang: ("안녕하세요 " if lang == "ko" else "Olá coração ")
                    + chr(0xAC00 + i)
                    + "."
                },
            )
            for i in range(210)
        ]

    def test_span_and_forms(self):
        text = "  20,000파운드에 도착했다. "
        self.assertEqual(
            [text[a:b] for k, a, b in ex.split(text) if k == "word"],
            ["20,000파운드에", "도착했다"],
        )
        self.assertEqual(ex.reading("ko", "word", "3시", {}), "3시")
        self.assertEqual(
            ex.reading("ko", "word", "3시", {"word|3시": "세 시"}), "세 시"
        )
        self.assertEqual(ex.reading("pt", "passage", "3 horas", {}), "3 horas")
        text = "São João disse: d’água. " + "longo " * 90
        spans = [text[a:b] for k, a, b in ex.split(text) if k == "passage"]
        self.assertEqual(" ".join(spans), text.strip())
        self.assertTrue(all(len(x) <= 256 for x in spans))

    def test_both_queues(self):
        for lang in ("ko", "pt"):
            folder = ex.OUT / lang / "rehearsal"
            ex.build(lang, "rehearsal", self.fixtures(lang), {}, "test", folder)
            f = Fleet(folder, ex.OUT, 1)
            self.addCleanup(f.db.close)
            ex.check(f.db, lang, "rehearsal", "test")
            f.register("w", "secret")

            def send(route, f=f, **x):
                with f.db:
                    return f.handle("w", "secret", "session", route, x)

            send(
                "event",
                event="start",
                worker_sha256=ex.digest((ex.here / "worker.py").read_bytes()),
                revision=worker.REVISIONS["1.7B"],
                backend="sdpa",
            )
            data = send("input")
            self.assertEqual(set(data["refs"]), set(ex.PAIRS[lang]))
            for label, _, items, *_ in worker.catalog(data):
                send(
                    "event",
                    event="batch",
                    test=label,
                    seconds=0.2,
                    keys=[i[:2] for i in items],
                    bad=[False] * len(items),
                )
            f.tick(time.time())
            job = send("next")
            for v, j, ref, t in job["items"]:
                self.assertEqual(v, ref)
                self.assertEqual(
                    t,
                    f.db.execute(
                        "select text from units u join jobs j on j.unit=u.id where j.id=?",
                        (j,),
                    ).fetchone()[0],
                )
            send(
                "event",
                event="batch",
                test=job["id"],
                seconds=1,
                keys=[i[:2] for i in job["items"]],
                bad=[False] * len(job["items"]),
            )
            send(
                "audio",
                test=job["id"],
                clips=[
                    [*i[:2], base64.b64encode(sound()).decode()] for i in job["items"]
                ],
            )
            self.assertEqual(
                f.db.execute(
                    "select count(*) from jobs where state='accepted'"
                ).fetchone()[0],
                len(job["items"]),
            )
            f.db.execute(
                "update units set text='changed' where id=(select min(id) from units)"
            )
            with self.assertRaises(ValueError):
                ex.check(f.db, lang, "rehearsal", "test")

    def test_gates(self):
        lang = "ko"
        home = ex.OUT / lang
        args = SimpleNamespace(
            expansion=lang,
            folder=home / "full",
            store=home / "masters",
            port=ex.PORT[lang],
        )
        for scope in ("rehearsal", "full"):
            ex.build(lang, scope, self.fixtures(lang), {}, "sig", home / scope)
        db = sqlite3.connect(home / "full/queue.db")
        self.addCleanup(db.close)
        with (
            patch.object(ex, "inputs", return_value=([], ["missing"], {}, "sig")),
            self.assertRaises(ValueError),
        ):
            ex.validate_launch(db, args)
        with patch.object(ex, "inputs", return_value=([], [], {}, "sig")):
            with self.assertRaises(ValueError):
                ex.validate_launch(db, args)
            audio = checked(sound(), "word", "test")[1]
            sha = ex.digest(audio)
            save(clip(args.store, sha), audio)
            prior = sqlite3.connect(home / "rehearsal/queue.db")
            with prior:
                prior.executemany(
                    "insert into meta values(?,?)",
                    [("store", str(args.store)), ("image", ex.IMAGE)],
                )
                prior.execute("update jobs set state='accepted',sha=?", (sha,))
            prior.close()
            ex.review(lang, "sig", "review")
            with self.assertRaises(FileNotFoundError):
                ex.validate_launch(db, args)
            ex.review(lang, "sig", "approve")
            self.assertEqual(ex.validate_launch(db, args), "sig")
            clip(args.store, sha).write_bytes(b"broken")
            with self.assertRaises(ValueError):
                ex.validate_launch(db, args)

    def test_shared_limit(self):
        with patch.object(
            controller,
            "api",
            return_value={
                "container_groups_quotas": {
                    "container_replicas_quota": 80,
                    "container_replicas_used": 48,
                }
            },
        ):
            self.assertEqual(controller.sentence_headroom(), 0)


class SpokenPolicy(unittest.TestCase):
    def test_numbers(self):
        for text, want in {
            "1.000": "mil",
            "1,70": "um vírgula setenta",
            "11h30": "onze horas e trinta",
            "2h05": "duas horas e cinco",
            "117": "cento e dezessete",
            "1846": "mil oitocentos e quarenta e seis",
            "16A": "dezesseis A",
            "3º": "terceiro",
            "14.000": "quatorze mil",
        }.items():
            self.assertEqual(ex.reading("pt", "word", text, {}), want)
        for text, want in {
            "Cerca de 1,70 m": "Cerca de um metro e setenta centímetros",
            "Economizar US$ 5,00 [": "Economizar cinco dólares americanos",
            "£ 4 por semana": "quatro libras por semana",
            "£ 2.200": "duas mil e duzentas libras",
            "Nascido em 1846.": "Nascido em 1846.",
            "US$ 1,05": "um dólar americano e cinco centavos",
        }.items():
            self.assertEqual(ex.reading("pt", "passage", text, {}), want)
        for t in ("18—", "£ 27 10 s.", "33rd", "26h80", "1.23", "§1", "007"):
            self.assertIsNone(ex.reading("pt", "passage", t, {}), t)

    def test_korean(self):
        for t in ("10월", "11시 15분에", "A부터", "B부서의", "1,000파운드"):
            self.assertEqual(ex.reading("ko", "word", t, {}), t)
        for t in ("24마력", "H-P", "VII", "Lee"):
            self.assertIsNone(ex.reading("ko", "word", t, {}))
        self.assertEqual(ex.reading("ko", "word", "VII", {"word|VII": "칠"}), "칠")

    def test_adaptive_bounds(self):
        year = "mil oitocentos e quarenta e seis"
        for t in (year, "dreitausendneunhundertneunundneunzig"):
            self.assertFalse(checked(sound(3.12), "word", t)[0])
            self.assertEqual(checked(sound(6.2), "word", t)[0], "long word")
        self.assertEqual(checked(sound(3.12), "word", year, silma=True)[0], "long word")
        self.assertEqual(checked(sound(3.12), "word", "Schürze")[0], "long word")
        self.assertEqual(worker.word_cap(["casa"]), 64)
        self.assertGreater(worker.word_cap([year]), 64)


class ReviewedPrompts(unittest.TestCase):
    def test_source_bound_and_preserves_offsets(self):
        t = "Tudo bem.”}§1"
        d = {
            "stop": 10,
            "target_sha": ex.digest(t.encode()),
            "forms": {"word|Tudo": "teste"},
        }
        spans = list(ex.reviewed_spans(t, d))
        self.assertEqual(spans[0][3], "teste")
        self.assertEqual(
            [t[a:b] for k, a, b, *_ in spans if k == "passage"], ["Tudo bem.”"]
        )
        changed = list(ex.reviewed_spans(t + "!", d))
        self.assertIsNone(changed[0][3])
        self.assertEqual(changed[-1][2], len(t) + 1)

    def test_split(self):
        text = "O valor, porém, era £ 700."
        decision = {"break": 8, "target_sha": ex.digest(text.encode())}
        pieces = [
            text[a:b]
            for k, a, b, *_ in ex.reviewed_spans(text, decision)
            if k == "passage"
        ]
        self.assertEqual(" ".join(pieces), text)
        self.assertEqual(
            ex.reading("pt", "passage", pieces[1], {}), "porém, era setecentas libras."
        )
