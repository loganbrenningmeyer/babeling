import sqlite3
import unittest

import catalog


class CampaignTests(unittest.TestCase):
    def test_sentence_queue_cannot_retire_originals(self):
        src = sqlite3.connect(":memory:")
        self.addCleanup(src.close)
        ledger = sqlite3.connect(":memory:")
        self.addCleanup(ledger.close)
        catalog.setup(ledger)
        src.executescript(
            "CREATE TABLE meta(key,value);CREATE TABLE jobs(id,sha,state);INSERT INTO meta VALUES('scope','sentence-v1');"
        )
        ledger.execute("INSERT INTO take(run,job,master) VALUES ('same',1,'original')")
        with self.assertRaisesRegex(ValueError, "sentence campaign"):
            catalog.ingest(src, ledger, "same")
        self.assertEqual(
            ledger.execute("SELECT master,live FROM take").fetchall(), [("original", 1)]
        )
