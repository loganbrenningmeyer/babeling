import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import catalog_eight as run


class RunnerTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.out = self.base / "full"
        self.row = dict(
            book="test",
            page=8,
            src="en",
            ref={"sha256": "abc"},
            targets=["ja", "ko"],
            paragraphs=[dict(par_id=2, sentences=[dict(sent_id=7, source="The cat sleeps.")])],
        )
        self.client = Mock()
        self.client.with_options.return_value = self.client
        self.enterContext(patch.object(run.luna_translation, "client", return_value=self.client))
        self.client.files.create.return_value.id = "input"
        self.client.batches.create.return_value = SimpleNamespace(id="test", status="validating")
        with patch.object(run, "records", return_value=[self.row]):
            run.prepare(self.out, False)

    def test_corrupt_input(self):
        (self.out / "plan.jsonl").write_text("{}")
        with self.assertRaises(ValueError):
            run.submit(self.base, self.out, 1)
        self.client.files.create.assert_not_called()

    def test_crash_after_upload(self):
        self.client.batches.create.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            run.submit(self.base, self.out, 2)
        run.submit(self.base, self.out, 2)
        self.client.batches.create.assert_called_once()
        self.client.batches.retrieve.return_value = SimpleNamespace(
            id="recovered", input_file_id="input"
        )
        run.reconcile(self.base, self.client, "recovered")
        path = next((self.base / "jobs").glob("*/job.json"))
        self.assertEqual(run.read(path)["id"], "recovered")

    def test_replay_and_bad_output(self):
        run.submit(self.base, self.out, 2)
        run.submit(self.base, self.out, 2)
        self.client.batches.create.assert_called_once()
        folder = next((self.base / "jobs").iterdir())
        self.client.batches.retrieve.return_value = SimpleNamespace(
            id="test",
            input_file_id="input",
            status="completed",
            request_counts=None,
            errors=None,
            output_file_id="result",
            error_file_id=None,
        )

        def line(lang, slot, value):
            part = {"type": "output_text", "text": json.dumps({slot: value})}
            body = dict(
                status="completed",
                output=[dict(content=[part])],
                usage=dict(input_tokens=3, output_tokens=2),
            )
            return json.dumps(
                dict(custom_id="test:8:" + lang, response=dict(status_code=200, body=body))
            )

        self.client.files.content.return_value.text = "\n".join(
            [line("ko", "p3s1", "고양이가 잔다."), line("ja", "p3s8", "猫は眠る。")]
        )
        result = run.collect(folder, self.client)
        self.assertEqual(result["structural_pass"], 1)
        self.assertIn("test:8:ko", result["held"])
        self.assertEqual(run.collect(folder, self.client), result)
        self.client.files.content.assert_called_once()
        for _ in range(2):
            self.assertEqual(run.review(self.base, folder, 0)["accepted"], 1)
        target = self.base / "editions/test/pages/00008/ja.json"
        self.assertEqual(run.read(target)["paragraphs"][0]["sentences"][0]["sent_id"], 7)
        self.assertFalse(target.with_name("ko.json").exists())
        self.client.responses.create.assert_not_called()

    def test_hidden_paragraph_preserves_ids(self):
        pane = dict(
            words=["Title", "Two", "words"],
            spaces=["\n", " ", ""],
            sentIds=[0, 1, 1],
            parIds=[0, 1, 1],
            parToSentIds={"0": [0], "1": [1]},
            sentToWordIds={"0": [0], "1": [1, 2]},
        )
        keys = ["en-" + t for t in run.OLD if t != "en"]
        page = dict(
            directions={k: dict(reverse=False) for k in keys},
            alignments={k: dict(src=pane) for k in keys},
        )
        self.assertEqual(
            run.source_slots(page, "en", [2, [0]]),
            [dict(par_id=1, sentences=[dict(sent_id=1, source="Two words")])],
        )
        with self.assertRaises(ValueError):
            run.source_slots(page, "en", [3, [0]])
