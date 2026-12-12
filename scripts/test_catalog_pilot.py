"""Offline rehearsal of candidate assembly, resume and corruption checks."""
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import catalog_pilot as batch


class CandidateTest(unittest.TestCase):
    def test_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "snapshot/reader"

            def write(key, data):
                batch.save(source / key, data)
                return dict(key=f"{batch.SOURCE}/{key}", bytes=len(data), sha256=batch.digest(data))

            pane = dict(words=["A", "B", "C"], sentIds=[0, 0, 1],
                        sentToWordIds={"1": [2], "0": [0, 1]})
            page = dict(alignments={"en-fr": dict(src=pane, tgt=pane, align={})})
            first = write("book/pages/00001.json.gz", gzip.compress(batch.encode(page)))
            blank = write("book/pages/00002.json.gz", gzip.compress(batch.encode(
                dict(alignments={"en-fr": None}))))
            manifest = dict(version=1, book="book", pages={"1": first, "2": blank}, images={})
            pins = {"book": write("book/manifest.json", batch.encode(manifest))}
            worker = MagicMock()
            remote = worker.CatalogPilot.return_value.score.remote
            remote.return_value = batch.MODEL, [({0: [0, 1]}, {0: [0], 1: [0]}), ({0: [0]}, {0: [0]})]
            with (patch.object(batch, "ROOT", source),
                  patch.object(batch, "production", return_value=(pins, {})),
                  patch.dict(sys.modules, {"api.modal_catalog_pilot": worker}),
                  patch.object(sys, "argv", ["catalog_pilot", "full"])):
                batch.main()
                batch.main()
                remote.assert_called_once_with([(["A", "B"], ["A", "B"]), (["C"], ["C"])])
                release = json.loads(next(Path(tmp).rglob("releases.json")).read_bytes())
                data = (Path(tmp) / release["book"]["key"]).read_bytes()
                self.assertEqual(batch.digest(data), release["book"]["sha256"])
                pages = json.loads(data)["pages"]
                self.assertEqual(pages["2"], blank)
                path = Path(tmp) / pages["1"]["key"]
                self.assertEqual(batch.digest(path.read_bytes()), pages["1"]["sha256"])
                a = json.loads(gzip.decompress(path.read_bytes()))["alignments"]["en-fr"]
                self.assertEqual(a["align"]["srcToTgt"], {"0": [0, 1], "2": [2]})
                path.write_bytes(b"damaged")
                with self.assertRaisesRegex(RuntimeError, "book page 1"):
                    batch.main()
                self.assertEqual(batch.digest((source / "book/pages/00001.json.gz").read_bytes()),
                                 first["sha256"])


if __name__ == "__main__":
    unittest.main()
