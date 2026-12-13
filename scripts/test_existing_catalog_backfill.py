"""Exercise the paid entry point offline, replacing provider I/O and the release roster."""
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import build_catalog as build
import catalog_backfill_runtime as runtime
import existing_catalog_backfill as backfill
from test_parallel_catalog import BatchDouble
from test_repair_catalog import align, edition


class Provider(BatchDouble):
    def __init__(self):
        super().__init__()
        self.responses = SimpleNamespace(create=self.respond)
        self.fail_once = True
        self.verdict = "accept"
        self.calls = []

    def create(self, **kwargs):
        if "file" in kwargs:
            assert kwargs["purpose"] == "batch"
            for line in kwargs["file"][1].splitlines():
                item = json.loads(line)
                assert item["method"] == "POST" and item["url"] == "/v1/responses"
                assert item["body"]["model"] == "gpt-6-luna"
                assert item["body"]["instructions"] == build.load_prompt("translate_keyed.txt", "en", "fr").strip()
        else:
            assert kwargs["endpoint"] == "/v1/responses" and kwargs["completion_window"] == "24h"
        return super().create(**kwargs)

    def content(self, key):
        lines = []
        for raw in self.data[key].splitlines():
            custom_id = json.loads(raw)["custom_id"]
            target = {"0:fr": {"p1s1": "La nuit tomba."},
                      "1:fr": {"p1s1": "La route était vide.", "p1s2": ""}}[custom_id]
            if self.verdict == "displaced" and custom_id == "1:fr":
                target["p1s1"] = "La route était sombre."
            body = dict(status="completed", output=[dict(content=[dict(type="output_text", text=json.dumps(target))])])
            lines.append(json.dumps(dict(custom_id=custom_id, response=dict(status_code=200, body=body))))
        return SimpleNamespace(text="\n".join(lines))

    def respond(self, **body):
        name = body["text"]["format"]["name"]
        payload = json.loads(body["input"])
        self.calls.append(name)
        assert body["model"] == "gpt-6-luna"
        if name == "result":
            assert payload == [{"p1s2": "I waited."}]
            assert "La route était" in body["instructions"]
            if self.fail_once:
                self.fail_once = False
                raise ConnectionError("interrupted during collection")
            result = {"p1s2": "J’attendis."}
            return SimpleNamespace(model_dump=lambda **_: dict(status="completed", output=[
                dict(content=[dict(type="output_text", text=json.dumps(result))])]))
        if name == "slot_coverage":
            assert payload["focus"] == ["p1s1"]
            suspect = self.verdict == "hold" or payload["passage"]["p1s1"][1] == "La route était sombre."
            result = {"issues": [dict(key="p1s1", focus_key="p1s1", evidence="Check the road description")]
                      if suspect else []}
        elif name == "coverage_review":
            result = {"issues": [] if self.verdict != "invalid" else [
                dict(key="p1s2", evidence="The waiting clause still needs review.")]}
        elif name == "coverage_patch":
            if self.verdict == "displaced":
                result = dict(decision="repair", reason="Restore empty road", targets={
                    "p1s1": "La route était vide.", "p1s2": "J’attendis."})
            else:
                result = {"decision":"hold", "reason":"Ambiguous source reading", "targets":{}}
        elif name == "coverage_conservation":
            assert payload["final"] == {"p1s1": "La route était vide.", "p1s2": "J’attendis."}
            result = dict(verdict="accept", keys=[], evidence="Both clauses preserved")
        elif "contradiction" in body["text"]["format"]["schema"]["properties"]:
            result = {"contradiction":True, "evidence":"independently confirmed"}
        else:
            raise AssertionError(f"Unexpected provider call {name}")
        return SimpleNamespace(status="completed", output_text=json.dumps(result))


class EntryPointTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.temp = Path(stack.enter_context(TemporaryDirectory()))
        self.out = self.temp/"out"
        base = self.temp/"published"
        epub = self.temp/"sample.epub"
        epub.write_bytes(b"fixture")
        checksum = backfill.sha(epub.read_bytes())
        for i, sentences in enumerate([["Night fell."], ["The road was empty.", "I waited."]]):
            build.save(build.edition_path(base,i,"en"), edition(*sentences))
        m = dict(source="en", pages=2, model="gpt-6-luna", source_layout="layout.json", source_file_sha256=checksum)
        build.save(base/"manifest.json", m)
        build.save(base/"layout.json", {"sha256":checksum})
        row = dict(id="sample", source="en", input_path=str(epub), bundle=str(base), missing=["fr"])
        stack.enter_context(patch.object(backfill, "inventory", return_value=([row],{})))
        release = self.temp / "release"
        build.save(release / "production/verification.json", {"books": 1})
        stack.enter_context(patch.object(backfill, "RELEASE", release))
        stack.enter_context(patch.object(backfill, "live_catalog", return_value={"books": 1}))
        stack.enter_context(patch.object(backfill, "OUTPUT", self.out))
        self.api = Provider()
        stack.enter_context(patch.object(build.luna_translation, "client", return_value=self.api))
        self.worker = Mock()
        self.worker.align.remote.side_effect = self.model_alignment
        stack.enter_context(patch.object(backfill, "providers", return_value=(
            self.api, self.worker, dict(worker={"sha256":"fixture"}))))
        identity = {"sha256":"fixture"}
        self.canary = stack.enter_context(patch.object(backfill, "paid_canary", return_value={
            "worker":identity, "files":runtime.worker_files(identity), "task":"ta-fixture", "reader_version":runtime.READER_ALIGNMENT_VERSION}))
        stack.enter_context(patch("parallel_catalog.time.sleep"))
        self.bundle = self.out/"bundles/sample"
        self.start = lambda: backfill.execute(SimpleNamespace(action="run",book=None))

    @staticmethod
    def model_alignment(payload):
        from api.schemas.align import AlignRequest
        req = AlignRequest.model_validate(payload)
        result = align(req)
        if len(req.paragraphs[0].sentences) == 2:
            for links in (result.align.src_to_tgt, result.align.tgt_to_src):
                for i in range(4):
                    links.pop(i, None)
        return dict(src=result.src.model_dump(), tgt=result.tgt.model_dump(), align=result.align.model_dump(),
                    reverse_candidates={})

    def test_resume_mid_collection_through_scoped_repair_and_sparse_review(self):
        with self.assertRaisesRegex(ConnectionError, "interrupted"):
            self.start()
        first = build.edition_path(self.bundle,0,"fr")
        stamp, saved = first.stat().st_mtime_ns, first.read_bytes()
        self.assertEqual(len(build.read(self.bundle/"pending.json")), 1)
        self.assertFalse((self.bundle/"complete.json").exists())
        self.start()
        self.assertEqual((first.stat().st_mtime_ns,first.read_bytes()),(stamp,saved))
        self.assertEqual(len(self.api.jobs),1)
        self.assertEqual(build.read(build.edition_path(self.bundle,1,"fr")),edition("La route était vide.","J’attendis."))
        self.assertEqual(self.api.calls, ["result","result","coverage_review","slot_coverage"])
        self.assertEqual(backfill.completed(self.bundle),build.read(self.bundle/"manifest.json"))
        self.start()
        self.assertEqual(len(self.api.jobs),1)
        self.assertEqual(self.worker.align.remote.call_count,2)
        self.assertEqual(self.api.calls.count("slot_coverage"),1)
        self.assertEqual(self.canary.call_count, 1)

    def test_sparse_editorial_hold_prevents_completion(self):
        self.api.fail_once, self.api.verdict = False, "hold"
        with self.assertRaisesRegex(RuntimeError, "Editorial coverage review"):
            self.start()
        self.assertIn("coverage_patch",self.api.calls)
        self.assertTrue(any((self.bundle/".pending-span-audit").glob("*.json")))
        self.assertFalse((self.bundle/"complete.json").exists())
        self.assertTrue(build.edition_path(self.bundle,1,"en-fr").exists())
        calls = self.api.calls.copy()
        with self.assertRaisesRegex(RuntimeError, "Editorial coverage review"):
            self.start()
        self.assertEqual(self.api.calls,calls)
        self.assertFalse((self.bundle/"complete.json").exists())

    def test_invalid_saved_pair_cannot_keep_completion_marker(self):
        self.api.fail_once = False
        self.start()
        path = build.edition_path(self.bundle, 1, "en-fr")
        data = build.read(path)
        data["align"]["srcToTgt"] = {"0": [9999]}
        build.save(path, data)
        with self.assertRaisesRegex(RuntimeError, "invalid reader edition"):
            self.start()
        self.assertFalse((self.bundle/"complete.json").exists())
        self.assertTrue((self.bundle/".book-review.json").exists())

    def test_sparse_repair_is_rescored_and_reviewed_before_completion(self):
        self.api.fail_once, self.api.verdict = False, "displaced"
        self.start()
        backfill.completed(self.bundle)
        self.assertEqual(self.api.calls.count("slot_coverage"),2)
        self.assertIn("coverage_conservation",self.api.calls)
        self.assertEqual(self.worker.align.remote.call_count,3)
        self.assertEqual(build.read(build.edition_path(self.bundle,1,"fr")), edition("La route était vide.","J’attendis."))

    def test_failed_translation_review_survives_resume(self):
        self.api.fail_once, self.api.verdict = False, "invalid"
        with self.assertRaisesRegex(RuntimeError,"need translation review"):
            self.start()
        self.assertFalse(build.edition_path(self.bundle,1,"fr").exists())
        self.assertTrue((self.bundle/".translation-review/00002-fr.json").exists())
        prior = self.api.calls.copy()
        with self.assertRaisesRegex(RuntimeError,"need translation review"):
            self.start()
        self.assertEqual(self.api.calls,prior)
        self.assertEqual(len(self.api.jobs),1)
        self.assertFalse((self.bundle/"complete.json").exists())

    def test_bad_worker_stops_before_upload(self):
        self.canary.side_effect = runtime.paid_canary
        call = self.worker.align.spawn.return_value
        call.object_id = "fc-test"
        call.get.return_value = {}
        call.get_call_graph.return_value = [SimpleNamespace(function_call_id="fc-test",task_id="")]
        active = patch.object(runtime, "active_canary_task", return_value="ta-test")
        active.start()
        self.addCleanup(active.stop)
        task_lookup = patch.object(runtime, "logged_canary_task", return_value="ta-test")
        lookup = task_lookup.start()
        self.addCleanup(task_lookup.stop)
        self.worker.align.spawn.side_effect = lambda payload: (
            setattr(call.get, "return_value", self.model_alignment(payload)) or call)
        with patch.object(runtime.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stdout="different  /model/align.ckpt\n")) as attempted:
            with self.assertRaisesRegex(ValueError, "checkpoint or loader mismatch"):
                self.start()
        lookup.assert_not_called()
        self.assertIn("ta-test", attempted.call_args.args[0])
        self.assertFalse(self.api.data or self.api.jobs)
        def matching(command, **_):
            paths = command[command.index("sha256sum")+1:]
            lines = [f"fixture  {paths[0]}"]
            for remote in paths[1:]:
                lines.append(f"{backfill.sha((build.ROOT/remote.removeprefix('/app/')).read_bytes())}  {remote}")
            return SimpleNamespace(returncode=0, stdout="\n".join(lines))
        with patch.object(runtime.subprocess, "run", side_effect=matching):
            receipt = runtime.paid_canary(self.worker, {"sha256":"fixture"})
        self.assertEqual((receipt["task"], receipt["reader_version"]), ("ta-test", runtime.READER_ALIGNMENT_VERSION))
        lookup.return_value = "ta-another-worker"
        with patch.object(runtime.subprocess, "run", side_effect=matching):
            with self.assertRaisesRegex(ValueError, "differs from verified task"):
                runtime.paid_canary(self.worker, {"sha256":"fixture"})

    def test_late_worker_log_can_arrive_after_empty_poll(self):
        with patch.object(runtime, "_logged_canary_task", side_effect=[None, "ta-late"]) as logs:
            self.assertEqual(runtime.logged_canary_task("fc-late"), "ta-late")
        self.assertEqual(logs.await_count, 2)

    def test_canary_only_never_uploads(self):
        backfill.execute(SimpleNamespace(action="canary", book=None))
        self.assertTrue((self.out/"worker-canary.json").is_file())
        self.assertFalse(self.api.data or self.api.jobs)
        self.assertFalse((self.bundle/"alignment-worker.json").exists())


if __name__ == "__main__":
    unittest.main()
