import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import finish_catalog_eight as f

c = f.c


class FinishTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.folder = self.base / "jobs" / "foo"
        self.row = {
            "book": "alice",
            "page": 8,
            "targets": ["ja"],
            "src": "en",
            "paragraphs": [
                {
                    "par_id": 2,
                    "sentences": [{"sent_id": 7, "source": "The cat sleeps."}],
                }
            ],
        }
        self.good = {
            "paragraphs": [
                {"par_id": 2, "sentences": [{"sent_id": 7, "target": "猫は眠る。"}]}
            ]
        }
        self.api = Mock()
        self.enterContext(
            patch.object(c.luna_translation, "client", return_value=self.api)
        )

    def test_cached_recovery_and_resume(self):
        body = self.api.responses.create.return_value
        body.status = "completed"
        body.output_text = json.dumps({"p3s8": "猫は眠る。"})
        body.usage.model_dump.return_value = {"input_tokens": 10, "output_tokens": 20}
        for _ in range(2):
            result = f.process(self.base, self.folder, self.row, None, {}, "")
            self.assertFalse(result["issues"])
            self.assertEqual(c.read(f.destination(self.base, self.row)), self.good)
        self.api.responses.create.assert_called_once()

    def test_full_recheck_and_hold(self):
        key = f.page_key(self.row)
        for filename, data in [("sources", [self.row]), ("drafts", {key: self.good})]:
            c.save(self.folder / (filename + ".json"), data)

        def sha(name):
            return c.digest((self.folder / name).read_bytes())

        c.save(
            self.folder / "job.json",
            {"sources": sha("sources.json"), "id": "a", "reserved": {key: "x"}},
        )
        c.save(
            self.folder / "result.json",
            {
                "held": {},
                "drafts_sha256": sha("drafts.json"),
                "usage": {"input_tokens": 0, "output_tokens": 0},
            },
        )
        with (
            patch.object(
                c, "acceptance_errors", side_effect=[{2: "repair"}, {2: "unresolved"}]
            ) as check,
            patch.object(
                f,
                "retranslate",
                return_value=f.TranslationResponsePayload.model_validate(self.good),
            ),
            ThreadPoolExecutor(1) as pool,
        ):
            for _ in range(2):
                f.finish(self.base, self.folder, {("alice", 8): "next"}, pool)
            self.assertEqual(check.call_count, 2)
            self.assertEqual(check.call_args.args[-1], "next")
        self.assertTrue(f.summary(self.base, [self.folder], 1))
        hold = c.read(self.base / "holds.json")[key]
        self.assertEqual(c.read(self.base / hold["file"])["draft"], self.good)
        self.assertFalse(f.destination(self.base, self.row).exists())

    def test_blank_repair(self):
        raw = {
            "status": "completed",
            "output": [{"content": [{"type": "output_text", "text": '{"p3s8":""}'}]}],
        }
        with patch.object(
            f,
            "retranslate",
            return_value=f.TranslationResponsePayload.model_validate(self.good),
        ) as repair:
            result = f.process(self.base, self.folder, self.row, None, raw, "")
            self.assertIn("Blank translation", repair.call_args.args[2][2])
            self.assertFalse(result["issues"])
            self.assertEqual(c.read(f.destination(self.base, self.row)), self.good)

    def test_duplicate(self):
        for path in ["a", "b"]:
            c.save(
                self.base / "jobs" / path / "job.json",
                {"reserved": {"key": "sig"}, "id": path},
            )
        with self.assertRaises(RuntimeError):
            f.inventory(self.base, {"key": "sig"})

    def test_capacity_rejection_only(self):
        folder = self.base / "jobs" / c.digest(b"input")
        c.save(
            folder / "job.json",
            {"id": "old", "file": "source", "reserved": {"key": "sig"}},
        )
        (folder / "requests.jsonl").write_bytes(b"input")
        c.save(folder / "status.json", {"status": "failed"})
        c.save(folder / "drafts.json", {})
        c.save(folder / "errors.json", {"data": [{"code": "token_limit_exceeded"}]})
        report = {
            "id": "old",
            "status": "failed",
            "counts": {"completed": 1},
            "usage": {},
        }
        c.save(folder / "result.json", report)
        with self.assertRaises(RuntimeError):
            f.retry_capacity(folder, self.api)
        report["counts"]["completed"] = 0
        c.save(folder / "result.json", report)
        remote = self.api.batches.retrieve.return_value
        remote.status = "failed"
        remote.input_file_id = "source"
        remote.output_file_id = remote.error_file_id = None
        remote.errors.data = [Mock(code="token_limit_exceeded")]
        remote.request_counts = None
        self.api.with_options.return_value.batches.create.return_value.id = "new"
        f.retry_capacity(folder, self.api)
        self.assertEqual(c.read(folder / "job.json")["id"], "new")
        self.assertEqual(c.read(folder / "rejected/old/job.json")["id"], "old")
        self.assertFalse((folder / "result.json").exists())
        self.assertFalse(f.capacity_rejection(folder))

    def test_uppercase_blank_with_page_wide_ids(self):
        from repair_catalog import sentence_repair_scope

        for prefix, expected in [(False, {7}), (True, {3, 7})]:
            req = c.TranslationRequestPayload.model_validate(self.row)
            draft = f.TranslationResponsePayload.model_validate(self.good)
            source = req.paragraphs[0].sentences
            target = draft.paragraphs[0].sentences
            source[0].source = "L’OPTIMISME"
            target[0].target = ""
            if prefix:
                source.insert(
                    0,
                    source[0].model_copy(
                        update={"sent_id": 3, "source": "CHAPITRE IV."}
                    ),
                )
                target.insert(
                    0, target[0].model_copy(update={"sent_id": 3, "target": "第四章"})
                )
            findings = {2: "p3s8: Blank translation: restore this source slot."}
            self.assertEqual(sentence_repair_scope(req, draft, findings), {2: expected})

    def test_index_error_quarantines_only_one_page(self):
        with (
            patch.object(
                c, "acceptance_errors", side_effect=IndexError("bad position")
            ),
            patch.object(f.traceback, "print_exc"),
        ):
            result = f.process(self.base, self.folder, self.row, self.good, {}, "")
        self.assertIn("IndexError", result["issues"]["review"])
        self.assertFalse(f.destination(self.base, self.row).exists())
        self.assertTrue(list(self.folder.glob("checks/*/hold.json")))

    def test_clean_portuguese_draft_needs_no_review_call(self):
        self.row["targets"] = ["pt"]
        self.good["paragraphs"][0]["sentences"][0]["target"] = "O gato dorme."
        entry = f.process(self.base, self.folder, self.row, self.good, {}, "")
        self.assertFalse(entry["issues"])
        self.assertNotIn("audit", entry)
        self.assertEqual(entry["calls"], 0)
        self.api.responses.create.assert_not_called()
        self.assertEqual(c.read(f.destination(self.base, self.row)), self.good)

    def test_unresolved_portuguese_validation_still_holds(self):
        self.row["targets"] = ["pt"]
        with patch.object(c, "acceptance_errors", return_value={"review": "unresolved"}), patch.object(
            f, "retranslate", side_effect=lambda req, ed, *a, **kw: ed
        ) as repair:
            entry = f.process(self.base, self.folder, self.row, self.good, {}, "")
        repair.assert_called_once()
        self.assertTrue(entry["issues"])
        self.assertFalse(f.destination(self.base, self.row).exists())


class CancelledBatch(unittest.TestCase):
    def test_cancelled_batch_is_reviewed_but_failed_is_not(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        for status, expected in [("cancelled", 1), ("expired", 1), ("failed", 0)]:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / "job"
                folder.mkdir()
                with patch.object(f, "checked_plan", return_value=([], {})), patch.object(
                    f.c.luna_translation, "client"
                ), patch.object(f, "inventory", return_value=([folder], 0)), patch.object(
                    f.c, "collect", return_value=dict(id="b", status=status, held={})
                ), patch.object(
                    f, "summary", side_effect=[False, True]
                ), patch.object(f, "finish") as finish, patch.object(f.time, "sleep"):
                    f.run(Path(tmp), "sha")
                self.assertEqual(min(finish.call_count, 1), expected, status)
