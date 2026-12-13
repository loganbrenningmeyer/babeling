import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import expansion_gpu as gpu
import resume_expansion20b as resume
import watch_catalog
from api.schemas.align import AlignRequest


class Segmenter:
    def __init__(self):
        self.nlp = SimpleNamespace(pipe=lambda lines, **kwargs: iter(lines))

    def tokenize_with_spaces(self, text):
        return [self.nlp(text)], [""]


def request(text):
    return AlignRequest(
        src_lang="en",
        tgt_lang="de",
        paragraphs=[
            {
                "par_id": 0,
                "sentences": [
                    {"sent_id": 0, "source": text, "target": "Hallo"},
                    {"sent_id": 1, "source": "Yes", "target": "Ja"},
                ],
            }
        ],
    )


class GroupTest(unittest.TestCase):
    def scorer(self, remote, size=5):
        with patch.object(gpu, "get_segmenter", side_effect=lambda _: Segmenter()):
            return gpu.GroupedScorer(remote, Mock(), size)

    def test_concurrent_mapping_tail_and_edit(self):
        remote = Mock(
            side_effect=lambda pairs: (
                gpu.pilot.MODEL,
                [({0: [0]}, {0: [0]}) for _ in pairs],
            )
        )
        scorer = self.scorer(remote)
        with ThreadPoolExecutor(10) as pool:
            results = list(pool.map(scorer, [request(str(i)) for i in range(13)]))
        self.assertLess(remote.call_count, 13)
        for i, result in enumerate(results):
            self.assertEqual(result.src.words, [str(i), "Yes"])
            self.assertEqual(result.tgt.spaces, [" ", ""])
            self.assertEqual(result.align.src_to_tgt, {0: [0], 1: [1]})
        self.assertEqual(scorer(request("edited")).src.words[0], "edited")

    def test_model_or_cardinality_failure_wakes_waiters(self):
        for reply in [("wrong", [({}, {})] * 4), (gpu.pilot.MODEL, [])]:
            scorer = self.scorer(Mock(return_value=reply), 2)
            with ThreadPoolExecutor(2) as pool:
                jobs = [pool.submit(scorer, request("Hi")) for _ in range(2)]
                for job in jobs:
                    with self.assertRaisesRegex(ValueError, "Wrong Pilot"):
                        job.result(timeout=3)

    def test_separate_meter_and_restart(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(resume.e, "metered", side_effect=[17.37, 27.4]),
        ):
            path = Path(tmp) / "new.json"
            resume.Budget(path).check()
            with self.assertRaisesRegex(ValueError, "credits"):
                resume.Budget(path).check()
            self.assertEqual(resume.build.read(path)["start"], 17.37)

    def test_watcher(self):
        ps = SimpleNamespace(
            stdout="01:20 python -u scripts/resume_expansion20b.py run"
        )
        with patch.object(watch_catalog.subprocess, "run", return_value=ps):
            self.assertEqual(
                watch_catalog.coordinator_runtimes()[resume.D / "bundles"], "01:20"
            )

    def test_batch_input_must_match(self):
        api = Mock()
        api.batches.list.return_value = [SimpleNamespace(id="j", input_file_id="wrong")]
        with self.assertRaisesRegex(ValueError, "Unexpected input"):
            resume.check_batches(api, {"j": {"file_id": "saved"}})
