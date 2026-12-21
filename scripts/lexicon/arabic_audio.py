"""Append indexed pronunciation evidence to a fresh copy of the repaired Arabic release."""

import json
import re
import shutil
import sqlite3
import sys
import unicodedata
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from .publish import fixtures
from .stage import checksum

PARENT = "e936b4166402c09f565b66c8e46052c88651cdcf8a574d5dc60a40ef8f40a72c"
EVIDENCE = "64aacc173e49f0d3d47e5ae6e735e23fd8d88f41de3b9c2a90dd0b1a72cd1a29"
MARKS = re.compile("[ـً-ْٰ]")
WORD = re.compile("[ء-غف-يً-ْٰ]{1,96}")
SCHEMA = """
CREATE TABLE ar_reading (
 form TEXT NOT NULL, source_id INTEGER NOT NULL, vocalized TEXT NOT NULL,
 ipa TEXT, kind TEXT NOT NULL, evidence_id INTEGER NOT NULL,
 PRIMARY KEY(form,source_id,vocalized)
) WITHOUT ROWID;
"""


def bare(s):
    return MARKS.sub("", s)


def norm(s):
    return unicodedata.normalize("NFC", s)


def standard_ipa(sounds):
    # Never take an explicitly regional, qualified or form-specific pronunciation.
    values = {
        s["ipa"][1:-1]
        for s in sounds
        if not any(s.get(k) for k in ("form", "tags", "raw_tags", "note", "topics"))
        and re.fullmatch(r"/[^/\s\[\](),;]{1,96}/", s.get("ipa") or "")
    }
    return values.pop() if len(values) == 1 else None


def rows(db):
    heads = defaultdict(list)
    pending = []
    sql = """select d.source_id,d.lemma,d.pos,d.gloss_lang,e.forms,e.sounds,e.tags
           from dict_entries d join evidence.dict_evidence e on e.id=d.source_id
           and e.edition=d.gloss_lang and e.spelling=d.spelling and e.pos=d.pos
           where d.lang='ar' and d.gloss_lang!='ar'"""
    for uid, lemma, pos, ed, raw, sounds, tags in db.execute(sql):
        word = norm(lemma)
        if not WORD.fullmatch(word) or not bare(word):
            continue
        if set(json.loads(tags)) & {
            "dialectal",
            "nonstandard",
            "obsolete",
            "archaic",
            "historical",
            "regional",
            "colloquial",
        }:
            continue
        forms = json.loads(raw)
        ipa = standard_ipa(json.loads(sounds))
        if ed != "en":
            # Edition-specific pronunciations are linked only on corroborating
            # spelling or IPA. A shared unmarked headword alone is not evidence.
            written = {word} if MARKS.search(word) else set()
            if ed == "de":
                written.update(
                    norm(f["form"])
                    for f in forms
                    if not f.get("tags")
                    and f.get("form")
                    and bare(norm(f["form"])) == bare(word)
                    and MARKS.search(f["form"])
                )
            pending.append((uid, bare(word), pos, written, ipa))
            continue
        variants = {}
        for f in forms:
            v = norm(f.get("form") or "")
            labels = set(f.get("tags", []))
            if (
                not WORD.fullmatch(v)
                or not MARKS.search(v)
                or not bare(v)
                or not re.search("[ًٌٍَُِٰ]", v)
            ):
                continue
            if labels & {
                "romanization",
                "dialectal",
                "archaic",
                "rare",
                "nonstandard",
                "alternative",
                "obsolete",
                "regional",
                "colloquial",
            }:
                continue
            if "canonical" in labels and bare(v) == bare(word):
                variants[v] = "canonical"
            elif pos in {"noun", "adj", "verb", "name"} and (
                f.get("source") in {"declension", "conjugation"} or "plural" in labels
            ):
                variants.setdefault(v, "inflected")
        canonical = [v for v, k in variants.items() if k == "canonical"]
        for v, kind in variants.items():
            sound = ipa if kind == "canonical" and len(canonical) == 1 else None
            if kind == "canonical":
                heads[bare(v), pos].append((v, sound, uid))
            yield bare(v), uid, v, sound, kind, uid

    def comparable(s):
        return re.sub("[.ˈˌ]", "", s or "")

    for uid, key, pos, written, ipa in pending:
        matches = {
            (v, sound): ref
            for v, sound, ref in heads[key, pos]
            if (not written or v in written)
            and (not ipa or comparable(ipa) == comparable(sound))
        }
        if len(matches) == 1 and (written or ipa):
            (v, sound), ref = next(iter(matches.items()))
            yield key, uid, v, sound, "canonical", ref
        elif len(written) == 1:
            v = written.pop()
            if WORD.fullmatch(v) and re.search("[ًٌٍَُِٰ]", v):
                yield key, uid, v, None, "canonical", uid


def build(parent, out):
    base = parent / "definitions.sqlite"
    evidence = parent / "evidence/ar.sqlite"
    if checksum(base) != PARENT or checksum(evidence) != EVIDENCE:
        raise ValueError("Unverified input pair")
    out.mkdir(parents=True)
    tmp = out / "definitions.partial"
    shutil.copyfile(base, tmp)
    with closing(sqlite3.connect(tmp, uri=True)) as db:
        db.execute("pragma cache_size=-180000")
        db.execute("attach ? as evidence", (evidence.resolve().as_uri() + "?mode=ro",))
        db.executescript(SCHEMA)
        db.executemany("insert into ar_reading values (?,?,?,?,?,?)", rows(db))
        meta = json.loads(db.execute("select data from manifest").fetchone()[0])
        meta["arabic_audio"] = {
            "parent": PARENT,
            "evidence": EVIDENCE,
            "compiler": checksum(Path(__file__)),
            "rows": dict(
                db.execute("select kind,count(*) from ar_reading group by kind")
            ),
        }
        db.execute("update manifest set data=?", (json.dumps(meta),))
        db.commit()
        print(meta["arabic_audio"], flush=True)
        fixtures(db)
        if db.execute("pragma integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Integrity check failed")
    meta.update(sha256=checksum(tmp), bytes=tmp.stat().st_size)
    (out / "manifest.json").write_text(json.dumps(meta, indent=2))
    tmp.rename(out / "definitions.sqlite")
    print("Verified", meta["sha256"])


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
