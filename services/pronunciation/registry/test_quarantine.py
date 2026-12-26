import sqlite3
import unittest

from quarantine import SIGNATURE, worklist


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE meta(key,value);
            CREATE TABLE jobs(id,unit,voice,state);
            CREATE TABLE units(id,lang,kind,text);
            CREATE TABLE spans(book,page,lang,lo,hi,unit);
            INSERT INTO units VALUES (155984,'de','passage','II'),
                (9,'de','word','II'),(10,'de','word','ii');
            INSERT INTO jobs VALUES (545793,155984,'deDEf-v6','quarantine'),
                (42,9,'v','quarantine'),(43,10,'v','quarantine'),
                (44,9,'v2','accepted');
            INSERT INTO spans VALUES ('book',1,'de',2,3,155984);
        """)
        self.db.execute("INSERT INTO meta VALUES ('signature',?)", (SIGNATURE,))

    def test_scope(self):
        rows = list(worklist(self.db))
        self.assertEqual([r[0] for r in rows], ['545793', '42', '43'])
        self.assertEqual(rows[0][6:8], ('number', 'zwei'))
        self.assertEqual(rows[1][6], 'unclassified')
        self.assertEqual(rows[2][-1], 'UNMAPPED')
        self.db.execute("UPDATE jobs SET voice='different'")
        self.assertEqual(next(worklist(self.db))[6], 'unclassified')

    def test_wrong_run(self):
        self.db.execute("DELETE FROM meta")
        with self.assertRaises(ValueError):
            list(worklist(self.db))
