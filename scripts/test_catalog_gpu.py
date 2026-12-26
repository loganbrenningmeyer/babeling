import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import catalog_gpu as gpu
import export_catalog_gpu as exporter


def page(n):
    return dict(
        book="fixture",
        page=n,
        slots=[[1, 3], [4, 8]],
        panes={
            lang: dict(words=["a", "b", "c"], spaces=[" ", "\n\n", ""], ends=[2, 3])
            for lang in gpu.LANGS
        },
    )


def edges():
    return {a + "-" + b: [[0, 0], [1, 1], [2, 2]] for a, b in gpu.PAIRS}


class TestGPU(unittest.TestCase):
    def test_decoder(self):
        self.assertEqual(len(gpu.PAIRS), 26)
        self.assertEqual(
            [(a, b) for a, b in gpu.PAIRS if gpu.decoder(a, b) == "student-blocks"],
            [("en", "ja"), ("ar", "ja")],
        )

    def test_legacy_mask(self):
        pane = dict(
            words=["hidden", "live", "tail"],
            spaces=[" ", " ", ""],
            sentIds=[0, 3, 8],
            parIds=[0, 1, 4],
            sentToWordIds={"0": [0], "3": [1], "8": [2]},
        )
        result = exporter.frozen(pane, [[1, 3], [4, 8]])
        self.assertEqual(result["words"], ["live", "tail"])
        self.assertEqual(result["originalStarts"], [1, 2])

    def test_new_panes(self):
        for lang, first, last, gap in (
            ("ko", "안녕.", "반가워!", " "),
            ("ja", "こんにちは。", "またね！", ""),
            ("ar", "مرحبا.", "أهلا!", " "),
        ):
            edition = {
                "paragraphs": [
                    {
                        "par_id": 4,
                        "sentences": [
                            {"sent_id": 8, "target": first},
                            {"sent_id": 9, "target": last},
                        ],
                    }
                ]
            }
            pane = exporter.new_pane(edition, [[4, 8], [4, 9]], lang)
            self.assertEqual(
                "".join(x + y for x, y in zip(pane["words"], pane["spaces"])), first + gap + last
            )
            with self.assertRaises(ValueError):
                exporter.new_pane(edition, [[4, 8], [4, 10]], lang)

    def test_verse_keeps_its_line_breaks(self):
        class Lossy:
            def tokenize_with_spaces(self, text):
                words = text.split()
                return words, [" "] * (len(words) - 1) + [""] if "\n" not in text else [""] * len(words)

        words, gaps = exporter.pane_tokens(Lossy(), "um dois,\ntres")
        self.assertEqual("".join(x + y for x, y in zip(words, gaps)), "um dois,\ntres")

    def test_damaged_edges(self):
        for bad in ([[0, 1], [1, 1], [0, 0]], [[0, 2]], [[1, 1], [1, 1]], [[-1, 1]]):
            with self.assertRaises(ValueError):
                gpu.validate_result(page(1), {**edges(), "ko-ja": bad})

    def test_approval_and_source_hash(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            row = dict(
                book="fixture",
                page=1,
                src="en",
                ref={"sha256": "s"},
                paragraphs=[],
                targets=list(gpu.NEW),
            )
            info = dict(model="m", prompts="p")
            with patch.object(exporter.c, "load_plan", return_value=(info, [row])):
                self.assertEqual(exporter.inventory(base, "full", base)[2], 4)
                path = base / "editions/fixture/pages/00001/ja.json"
                exporter.c.save(path, {"paragraphs": []})
                with patch.object(
                    exporter, "accepted", return_value={"fixture:1:ja": ("wrong", "wrong")}
                ):
                    with self.assertRaisesRegex(ValueError, "Stale"):
                        exporter.inventory(base, "full", base)

    def test_resume_and_checksums(self):
        with TemporaryDirectory() as tmp, patch.object(gpu, "load_model") as model, patch.object(
            gpu, "score_pages", side_effect=lambda _m, ps: [edges() for p in ps]
        ):
            root = Path(tmp)
            data = root / "data"
            out = root / "results"
            gpu.atomic(root / "runtime.json", gpu.encode(dict(files={})))
            digest = gpu.pack(data / "a.gz", [page(1), page(2)])
            gpu.atomic(
                data / "manifest.json",
                gpu.encode(
                    dict(
                        format=1,
                        pairs=gpu.PAIRS,
                        runtime=gpu.runtime(root),
                        pages=2,
                        shards=[dict(file="a.gz", digest=digest, pages=2)],
                    )
                ),
            )

            def run(limit=0, verify=False):
                return gpu.run(data, out, root, "cpu", 2, limit, verify)

            self.assertFalse(run(1)["complete"])
            self.assertEqual(run()["new_pages"], 1)
            model.reset_mock()
            self.assertTrue(run(verify=True)["complete"])
            self.assertEqual(run()["new_pages"], 0)
            model.assert_not_called()
            receipt = out / "fixture/00001.json.sha256"
            receipt.write_text("damaged")
            with self.assertRaisesRegex(ValueError, "checksum"):
                run()
            receipt.unlink()
            self.assertEqual(run()["new_pages"], 1)
            gpu.pack(data / "a.gz", [page(3)])
            with self.assertRaisesRegex(ValueError, "checksum"):
                run()
