"""Offline scheduler regression tests. No provider credentials are used."""
from contextlib import ExitStack
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import time
import unittest
from unittest.mock import Mock, patch

from rich.console import Console
from catalog_progress import CatalogProgress
from parallel_catalog import Book, edition_path, luna_translation, prepare, read, run, save
from babeling_nlp.schemas.translate import TranslationRequestPayload


class BatchDouble:
    def __init__(self):
        self.files = self
        self.batches = self
        self.data = {}
        self.jobs = {}

    def create(self, **kwargs):
        if 'file' in kwargs:
            key = str(len(self.data))
            self.data[key] = kwargs['file'][1]
            return SimpleNamespace(id=key)
        key = kwargs['input_file_id']
        self.jobs[key] = SimpleNamespace(id=key, status='completed', output_file_id=key, input_file_id=key)
        return self.jobs[key]

    def list(self):
        return iter(self.jobs.values())

    def retrieve(self, key):
        return self.jobs[key]

    def content(self, key):
        rows = []
        for line in self.data[key].splitlines():
            item = json.loads(line)
            payload = {'p1s1': 'Bonjour'}
            body = dict(status='completed', output=[{'content': [
                dict(type='output_text', text=json.dumps(payload))]}])
            rows.append(json.dumps(dict(custom_id=item['custom_id'],
                                        response=dict(status_code=200, body=body))))
        return SimpleNamespace(text='\n'.join(reversed(rows)))


class ParallelCatalogTest(unittest.TestCase):
    def setUp(self):
        # Scheduler doubles model timing, not word indices. Structural checks
        # against real alignment payloads are covered in test_repair_catalog.
        validation = patch("repair_catalog.alignment_findings", return_value=[])
        validation.start()
        self.addCleanup(validation.stop)

    def test_epub_for_new_build_and_txt_for_legacy_resume(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = dict(id="book", file="book.epub", legacy_file="book.txt", source="en", targets=["fr"])
            selection = root / "selection.json"
            save(selection, [entry])
            for name in ("book.epub", "book.txt"):
                (root / name).touch()
            output = root / "output"
            manifest = {"model": luna_translation.MODEL}
            with patch("parallel_catalog.prepare_book", return_value=([], {}, manifest)) as build:
                for expected in ("book.epub", "book.txt"):
                    with ExitStack() as locks:
                        prepare(selection, root, output, locks, time.monotonic())
                    self.assertEqual(build.call_args.args[1], root / expected)
                    save(output / "book/manifest.json", manifest)
                save(selection, [{**entry, "file": "book.txt"}])
                with ExitStack() as locks, self.assertRaisesRegex(ValueError, "EPUB"):
                    prepare(selection, root, root / "fresh", locks, time.monotonic())

    def book(self, out):
        save(out/"manifest.json", {"source": "en"})
        request = TranslationRequestPayload.model_validate({'paragraphs': [
            {'par_id': 0, 'sentences': [{'sent_id': 0, 'source': 'Hello'}]}]})
        for i in range(2):
            save(edition_path(out, i, 'en'), {'paragraphs': [
                {'par_id': 0, 'sentences': [{'sent_id': 0, 'target': 'Hello'}]}]})
        return Book(out, [request, request], {'fr': 'Translate'},
                    {'pairs': [['en','fr']]}, [])

    def test_peer_reservation_waits_then_refills(self):
        with TemporaryDirectory() as temp:
            b = self.book(Path(temp))
            api = BatchDouble()
            score = Mock()
            score.return_value.model_dump.return_value = {"aligned": True}
            counts = []

            def reserve():
                counts.append(len(api.jobs))
                return 1000000 if len(counts) == 1 else 0

            run([b], api, score, 2, 1000000, poll_seconds=0, reserve_tokens=reserve)
            self.assertEqual(counts, [0, 0])
            self.assertEqual(len(api.jobs), 1)
            self.assertEqual(score.call_count, 2)

    def test_resume_after_submission_and_skip_saved_results(self):
        with TemporaryDirectory() as temp:
            books = [self.book(Path(temp)/name) for name in ('first', 'second')]
            api = BatchDouble()
            score = Mock()
            score.return_value.model_dump.return_value = {'aligned': True}
            with patch.object(api, 'retrieve', side_effect=ConnectionError):
                with self.assertRaises(ConnectionError):
                    run(books, api, score, 4, 1_000_000, poll_seconds=0)
            self.assertEqual(len(api.jobs), 2)
            score.assert_not_called()
            for b in books:
                b.pending = read(b.out/'pending.json')
            run(books, api, score, 4, 1_000_000, poll_seconds=0)
            self.assertEqual(score.call_count, 4)
            self.assertEqual(len(api.jobs), 2)
            for b in books:
                self.assertEqual(read(b.out/'complete.json'), b.manifest)
                self.assertEqual(read(edition_path(b.out,1,'en-fr')), {'aligned':True})
                self.assertFalse(edition_path(b.out,1,'de').exists())
            run(books, api, score, 4, 1_000_000, poll_seconds=0)
            self.assertEqual(score.call_count, 4)
            self.assertEqual(len(api.jobs), 2)

    def test_resume_after_remote_accept_before_acknowledgment(self):
        with TemporaryDirectory() as temp:
            book = self.book(Path(temp))
            api = BatchDouble()
            score = Mock()
            score.return_value.model_dump.return_value = {}
            with patch('parallel_catalog.record_submission', side_effect=ConnectionError):
                with self.assertRaises(ConnectionError):
                    run([book], api, score, 2, 1_000_000, poll_seconds=0)
            with patch.object(api.batches, 'create', side_effect=AssertionError('duplicate batch')):
                run([book], api, score, 2, 1_000_000, poll_seconds=0)
            self.assertEqual(score.call_count, 2)
            self.assertFalse((book.out/'submitting.json').exists())

    def test_incomplete_page_retries_only_that_page(self):
        with TemporaryDirectory() as temp:
            book = self.book(Path(temp))
            api = BatchDouble()
            original = api.content

            def truncated(key):
                response = original(key)
                if key == '0':
                    response.text = response.text.splitlines()[0]
                return response

            score = Mock()
            score.return_value.model_dump.return_value = {}
            with patch.object(api, 'content', side_effect=truncated):
                run([book], api, score, 2, 1_000_000, poll_seconds=0)
            self.assertEqual(len(api.jobs), 2)
            retry = json.loads(api.data['1'])
            self.assertEqual(retry['custom_id'], '0:fr')
            self.assertIn('nonblank target', retry['body']['instructions'])
            self.assertEqual(score.call_count, 2)

    def test_dashboard_counts_saved_pages_on_resume_and_active_batch_separately(self):
        with TemporaryDirectory() as temp:
            out = Path(temp) / "sample"
            book = self.book(out)
            save(edition_path(out, 0, "fr"), read(edition_path(out, 0, "en")))
            save(edition_path(out, 0, "en-fr"), {"aligned": True})
            output = StringIO()
            console = Console(file=output, width=100)
            progress = CatalogProgress([book], 10, console)
            api = BatchDouble()
            score = Mock()
            score.return_value.model_dump.return_value = {}
            job_in_progress = SimpleNamespace(id="0", status="in_progress",
                                              request_counts=SimpleNamespace(completed=1))
            responses = iter([job_in_progress])

            def retrieve(key):
                return next(responses, api.jobs[key])

            with patch("catalog_progress.time.monotonic", return_value=80), \
                 patch("parallel_catalog.CatalogProgress", return_value=progress), \
                 patch.object(api, "retrieve", side_effect=retrieve), \
                 patch("parallel_catalog.time.sleep", side_effect=lambda _: console.print(progress.render())):
                run([book], api, score, 1, 1_000_000)

            log = output.getvalue()
            self.assertIn("Elapsed 0:01:10", log)
            self.assertRegex(log, r"sample\s+1/2\s+1/2\s+1/1\s+Translating")
            self.assertRegex(log, r"sample\s+2/2\s+2/2\s+–\s+Complete")
            self.assertIn("Books 1/1", log)
            self.assertEqual(score.call_count, 1)

    def test_watcher_counts_pages_while_collecting_same_batch(self):
        from build_catalog import collect_batch, translation_batch
        from watch_catalog import live_row

        with TemporaryDirectory() as temp:
            out = Path(temp) / "book"
            book = self.book(out)
            progress = CatalogProgress([book], time.monotonic())
            api = BatchDouble()
            keys = [(0, "fr"), (1, "fr")]
            api.data["batch"] = translation_batch(book.requests, book.prompts, keys, 0)
            job = SimpleNamespace(output_file_id="batch")
            progress.batch_active(book, "batch", 1, 2, polled=True)
            def snapshot():
                progress.write_snapshots()
                return live_row("Book", read(out / ".watch-progress.json"))
            pending = snapshot()
            self.assertEqual((pending.batch_done, pending.translated), (1, 0))
            progress.batch_collecting(book, "batch")
            accepted = []
            def observe(event, i, lang):
                progress.page_event(book, event, i, lang)
                if event == "Accepted":
                    row = snapshot()
                    accepted.append((row.translated, row.batch_size))
            collect_batch(api, job, keys, book.requests, out, on_page=observe)
            self.assertEqual(accepted, [(1, 0), (2, 0)])
            self.assertGreater(snapshot().last_poll, 0)

    def test_small_budget_splits_batch_and_waits_for_capacity(self):
        from parallel_catalog import translation_batch, estimated_tokens

        with TemporaryDirectory() as temp:
            b = self.book(Path(temp))
            api = BatchDouble()
            budget = estimated_tokens(len(translation_batch(b.requests, b.prompts, [(0, "fr")], 0)))
            score = Mock()
            score.return_value.model_dump.return_value = {}
            retrieve = api.retrieve

            def check_budget(key):
                self.assertLessEqual(sum(estimated_tokens(r["queue_units"]) for r in b.pending), budget)
                return retrieve(key)

            with patch.object(api, "retrieve", side_effect=check_budget):
                run([b], api, score, 1, budget, poll_seconds=0)
            self.assertEqual([json.loads(data)["custom_id"] for data in api.data.values()], ["0:fr", "1:fr"])

    def test_queue_rejection_then_validation_failure_preserves_other_batch(self):
        with TemporaryDirectory() as temp:
            books = [self.book(Path(temp)/name) for name in ('first', 'second')]
            api = BatchDouble()
            create = api.create
            accepted = []

            def create_with_limits(**kwargs):
                if kwargs.get("input_file_id") == "1":
                    raise RuntimeError("Enqueued token limit reached")
                job = create(**kwargs)
                if "input_file_id" in kwargs:
                    accepted.append(job.id)
                    if job.id == "2":
                        job.status = "failed"
                        job.output_file_id = None
                        job.errors = SimpleNamespace(data=[SimpleNamespace(code="token_limit_exceeded")])
                return job

            score = Mock()
            score.return_value.model_dump.return_value = {}
            with patch.object(api, "create", side_effect=create_with_limits):
                run(books, api, score, 2, 1000000, poll_seconds=0)
            self.assertEqual(accepted, ["0", "2", "3"])
            self.assertEqual(api.data["1"], api.data["3"])
            self.assertEqual(score.call_count, 4)
            self.assertTrue(all((book.out/"complete.json").exists() for book in books))

    def test_aligns_and_repairs_while_another_language_is_pending(self):
        from threading import Event

        with TemporaryDirectory() as temp:
            b = self.book(Path(temp))
            b.prompts["de"] = "German"
            b.manifest["pairs"].append(["en", "de"])
            api = BatchDouble()
            from parallel_catalog import translation_batch, estimated_tokens
            keys = [(0, "fr"), (1, "fr"), (0, "de"), (1, "de")]
            # Seed two accepted legacy batches, each with its original byte reservation.
            for subset in [keys[:2], keys[2:]]:
                data = translation_batch(b.requests, b.prompts, subset, 0)
                upload = api.files.create(file=("batch", data))
                job = api.batches.create(input_file_id=upload.id)
                b.pending.append(dict(name=job.id, keys=subset, queue_units=len(data)))
            b.checkpoint()
            aligned = Event()
            score = Mock()
            score.return_value.model_dump.side_effect = lambda **kwargs: aligned.set() or {}
            retrieve, content = api.retrieve, api.content

            def hold_german(key):
                if key == "1":
                    self.assertTrue(aligned.wait(2))
                    self.assertFalse((b.out/"complete.json").exists())
                    if "2" not in api.jobs:
                        return SimpleNamespace(id=key, status="in_progress")
                return retrieve(key)

            def incomplete(key):
                result = content(key)
                if key == "0":
                    result.text = result.text.splitlines()[0]
                return result

            with patch.object(api, "retrieve", side_effect=hold_german), patch.object(api, "content", side_effect=incomplete):
                run([b], api, score, 2, estimated_tokens(sum(len(d) for d in api.data.values())), poll_seconds=0)
            self.assertEqual(json.loads(api.data["2"])["custom_id"], "0:fr")
            self.assertEqual(score.call_count, 4)
            self.assertTrue((b.out/"complete.json").exists())

    def test_exhausted_page_does_not_block_other_books(self):
        with TemporaryDirectory() as temp:
            failed, healthy = [self.book(Path(temp)/name) for name in ("failed", "healthy")]
            failed.manifest["source"] = "en"
            save(failed.out/"translation-retries.json", {"0:fr": 3})
            score = Mock()
            score.return_value.model_dump.return_value = {}
            with patch("repair_catalog.retranslate", side_effect=ValueError("invalid")):
                with self.assertRaisesRegex(RuntimeError, "need translation review"):
                    run([failed, healthy], BatchDouble(), score, 2, 1000000, poll_seconds=0)
            self.assertFalse((failed.out/"complete.json").exists())
            self.assertTrue((healthy.out/"complete.json").exists())
            self.assertTrue(edition_path(failed.out, 1, "en-fr").exists())

    def test_partition_failure_holds_one_pair(self):
        with TemporaryDirectory() as temp:
            book = self.book(Path(temp))
            valid = Mock()
            valid.model_dump.return_value = {"aligned": True}
            score = Mock(side_effect=[ValueError("Invalid sentence partition"), valid])
            with self.assertRaisesRegex(RuntimeError, "need translation review"):
                run([book], BatchDouble(), score, 1, 1000000, poll_seconds=0, keep_holds=True)
            self.assertEqual(len(list((book.out/".alignment-review").glob("*.json"))), 1)
            self.assertEqual(len(list((book.out/"pages").glob("*/en-fr.json"))), 1)
            self.assertFalse((book.out/"complete.json").exists())
            run([book], BatchDouble(), Mock(return_value=valid), 1, 1000000, poll_seconds=0, keep_holds=True)
            self.assertFalse(list((book.out/".alignment-review").glob("*.json")))
            self.assertTrue((book.out/"complete.json").exists())

    def test_no_complete_marker_on_alignment_failure(self):
        with TemporaryDirectory() as temp:
            book = self.book(Path(temp))
            with self.assertRaisesRegex(ValueError, 'student'):
                run([book], BatchDouble(), Mock(side_effect=ValueError('student')),
                    1, 1_000_000, poll_seconds=0)
            self.assertFalse((book.out/'complete.json').exists())
            self.assertTrue(edition_path(book.out, 0, 'fr').exists())


if __name__ == '__main__':
    unittest.main()
