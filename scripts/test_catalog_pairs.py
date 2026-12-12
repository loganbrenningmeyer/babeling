import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

import catalog_pairs as c


def source(blank=False):
    docs = {lang: dict(catalog_book_id="test", original_lang="fr", src_lang=lang,
                       pages=[dict(page_number=1, id=i)]) for i, lang in enumerate(sorted(c.LANGS))}
    def pane(lang):
        return dict(words=[lang], sentIds=[0], sentToWordIds={"0":[0]})
    pairs, views = {}, {}
    for lang in c.LANGS - {"fr"}:
        x, y = sorted(("fr",lang))
        pairs[x+"-"+y] = None if blank else dict(
            src=pane(x), tgt=pane(y), readerAlignmentVersion=5,
            align=dict(srcToTgt={"0":[0]}, tgtToSrc={"0":[0]}))
        views[x+"-"+y] = dict(text="" if blank else y, reverse=False)
        views[y+"-"+x] = dict(text="" if blank else x, reverse=True)
    return dict(version=1, documents=docs, directions=views, alignments=pairs)


class TestPairs(unittest.TestCase):
    def test_only_new_and_reversible(self):
        p = source()
        score = Mock(return_value=(c.MODEL, [({0:[0]}, {0:[0]})]*6))
        blob = c.complete(p,*c.plan(p),score)
        score.assert_called_once()
        pairs = score.call_args.args[0]
        self.assertEqual(len(pairs),6)
        self.assertFalse(any("fr" in x+y for x,y in pairs))
        self.assertEqual(c.verify(p,blob,"test",1,True),[])
        result = json.loads(gzip.decompress(blob))
        rows = list(c.translation_rows(result))
        self.assertEqual(len(rows),12)
        for row in rows:
            self.assertEqual(row["translated_text"],row["tgt_lang"])
            self.assertEqual(row["alignment_data"]["src"]["words"],[row["src_lang"]])
        result["directions"]["en-fr"]["text"] = "changed"
        with self.assertRaises(ValueError):
            c.verify(p,gzip.compress(c.encode(result)),"test",1,False)

    def test_image(self):
        p = source(True)
        score = Mock()
        blob = c.complete(p,*c.plan(p),score)
        score.assert_not_called()
        self.assertEqual(c.verify(p,blob,"test",1,True),[])

    def test_model_and_resume(self):
        p = source()
        with self.assertRaises(ValueError):
            c.complete(p,*c.plan(p),lambda _:("wrong",[]))
        with TemporaryDirectory() as folder:
            path = Path(folder)/"page.gz"
            entry = {"sha256":"current"}
            self.assertIsNone(c.resume(path,entry))
            c.save(path,b"data")
            c.save(path.with_suffix(".receipt"),c.encode([c.MODEL,"current",c.digest(b"data")]))
            self.assertEqual(c.resume(path,entry),b"data")
            with self.assertRaises(ValueError):
                c.resume(path,{"sha256":"stale"})
            c.save(path,b"bad")
            with self.assertRaises(ValueError):
                c.resume(path,entry)
