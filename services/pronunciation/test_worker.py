import base64
import io
import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

import worker


class WorkerTests(unittest.TestCase):
    def test_abc(self):
        data = {str(i): {"A": [0] * 96, "B": [0] * 80, "W": [0] * 48} for i in range(2)}
        for name, first in [("east", "W_0_0"), ("west", "C_0_0")]:
            with patch.object(worker, "name", name):
                jobs = list(worker.trials(data, "abc"))
                self.assertEqual(jobs[0][0], first)
                self.assertEqual(len({j[0] for j in jobs}), 34)

    def test_duplicate(self):
        item = ["en", "p1", "ref", "Hello"]
        job = {"id": "a", "items": [item, item], "kind": "passage"}
        with self.assertRaises(ValueError):
            list(worker.catalog({"refs": {"ref": []}, "batches": [job]}))

    def test_catalog(self):
        import numpy as np
        import soundfile as sf

        buf = io.BytesIO()
        audio = np.full(12000, 0.1, dtype="float32")
        sf.write(buf, audio, 24000, format="WAV")
        ref = [base64.b64encode(buf.getvalue()).decode(), "Hello", "English"]
        job = {
            "id": "shard1",
            "kind": "passage",
            "items": [["en", "p1", "ref", "Hello"]],
        }
        received = []

        def request(route, data):
            if route == "input":
                return json.dumps({"refs": {"ref": ref}, "batches": [job]})
            received.append((route, data))

        qwen = MagicMock()
        model = qwen.Qwen3TTSModel.from_pretrained.return_value
        model.generate_voice_clone.return_value = ([audio], 24000)
        torch = MagicMock()
        torch.cuda.get_device_name.return_value = "simulated"
        torch.__version__ = "test"
        torch.cuda.max_memory_allocated.return_value = 0
        torch.cuda.max_memory_reserved.return_value = 0
        with (
            patch.dict(sys.modules, torch=torch, qwen_tts=qwen),
            patch.dict(os.environ, SECONDS_LIMIT="300", ATTENTION="sdpa"),
            patch.object(worker, "suite", "catalog"),
            patch.object(worker, "request", request),
            patch.object(worker, "weights", return_value="mock"),
            patch.object(worker, "telemetry", return_value={}),
            patch.object(worker.signal, "alarm"),
        ):
            worker.run()
        self.assertEqual(model.create_voice_clone_prompt.call_count, 1)
        self.assertEqual([v["test"] for k, v in received if k == "audio"], ["shard1"])
        self.assertEqual(received[-1][1]["completed"], 1)
        self.assertEqual(received[-2][1]["event"], "uploaded")
