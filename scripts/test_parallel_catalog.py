"""Offline scheduler regression tests. No provider credentials are used."""
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from rich.console import Console
from catalog_progress import CatalogProgress
from parallel_catalog import Book, edition_path, read, run, save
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
    def book(self, out):
        request = TranslationRequestPayload.model_validate({'paragraphs': [
            {'par_id': 0, 'sentences': [{'sent_id': 0, 'source': 'Hello'}]}]})
        for i in range(2):
            save(edition_path(out, i, 'en'), {'paragraphs': [
                {'par_id': 0, 'sentences': [{'sent_id': 0, 'target': 'Hello'}]}]})
        return Book(out, [request, request], {'fr': 'Translate'},
                    {'pairs': [['en','fr']]}, [])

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
