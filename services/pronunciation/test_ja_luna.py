import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import ja_catalog
from ja_luna import key, merge
from ja_stage import resolve


class LunaTests(unittest.TestCase):
    def test_context(self):
        row = {"ja": "空の箱と空。", "source": "An empty box and the sky."}
        draft = resolve(row)
        x = merge(row, draft, "からのはことそら|から|はこ|そら")
        self.assertEqual(x["katakana"], "カラの箱とソラ。")
        self.assertEqual([v[-1] for v in x["words"] if v[2] == "空"], ["から", "そら"])
        self.assertNotEqual(key(draft), key(dict(draft, source="other")))
        with self.assertRaises(ValueError):
            merge(row, draft, "そら|そら")

    def test_no_substitution(self):
        for t, r in [
            ("列車", "でんしゃ"),
            ("置いて", "おいて"),
            ("一時間", "いち"),
            ("東京", "とうけい"),
        ]:
            g = {"東京": "とうきょう"}
            row = {"ja": t, "source": ""}
            d = resolve(row, g)
            x = merge(row, d, r + "|" + r, g)
            self.assertTrue(x["holds"], t)
            self.assertEqual(x["katakana"], d["katakana"])
            self.assertEqual(x["words"], d["words"])

    def test_staging(self):
        row = {"ja": "間を置く。", "source": "Pause.", "book": "test"}
        with (
            TemporaryDirectory() as root,
            patch.object(ja_catalog, "folder", Path(root)),
        ):
            p = Path(root)
            self.assertEqual(ja_catalog.stage([row], luna=True)[0], 1)
            (k,) = json.loads((p / "luna-requests.json").read_text())
            (p / "luna").mkdir()
            f = p / "luna/1.json"
            f.write_text(
                json.dumps({"keys": [k], "answers": {"0": "まおおく|ま|おく"}})
            )
            self.assertEqual(ja_catalog.stage([row], luna=True)[0], 0)
            x = json.loads((p / "draft.jsonl").read_text())
            self.assertEqual(x["katakana"], "マを置く。")
            self.assertEqual(x["words"][0][-1], "ま")
            f.write_text(json.dumps({"keys": [k], "answers": {"0": "ま"}}))
            self.assertEqual(ja_catalog.stage([row], luna=True)[0], 1)

    def test_selective(self):
        from ja_luna import targets

        row = {"ja": "私は窓を開けた。", "source": "I opened the window."}
        draft = resolve(row)
        self.assertEqual(targets(draft), {4})
        x = merge(row, draft, "わたしわまどおあけた|わたし|まど|あけ", selective=True)
        self.assertEqual(x["katakana"], "私は窓をアケた。")
        self.assertEqual(x["words"][0], draft["words"][0])
        self.assertFalse(x["holds"])
