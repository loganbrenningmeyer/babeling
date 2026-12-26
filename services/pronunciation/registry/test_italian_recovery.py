import sqlite3
import unittest

from italian_recovery import keyed, p


class ItalianKeys(unittest.TestCase):
    def test_missing_recording_cannot_shift_following_words(self):
        db = sqlite3.connect(":memory:")
        db.executescript("""
            create table file(id,name);
            create table utterance(id,file_id);
            create table word_interval(utterance_id,word_id,begin,end,duration);
            create table word(id,word,word_type);
            insert into file values(1,'first'),(2,'empty'),(3,'third');
            insert into utterance values(20,1),(10,2),(30,3);
            insert into word values(1,'ciao','speech'),(2,'mondo','speech'),(3,'sil','silence');
            insert into word_interval values(30,2,0.5,0.75,0.25),(20,2,0.1,0.5,0.4),
            (30,3,0,0.1,0.1),(10,3,0,0.4,0.4),(30,1,0.1,0.5,0.4);
        """)
        marks = keyed(db)
        self.assertEqual(set(marks), {"first", "third"})
        self.assertEqual(marks["third"], [[0.1, 0.5, "ciao"], [0.5, 0.75, "mondo"]])
        self.assertEqual(marks["first"], [[0.1, 0.5, "mondo"]])
        with self.assertRaises(ValueError):
            p.mfa_provider.group("mondo", marks["third"])
        db.close()
