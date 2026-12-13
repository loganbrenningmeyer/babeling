"""Derive lexical records and proposed relationships, without overwriting evidence."""

import sqlite3
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .evidence import LANGS, configure, dump, loads
from .policy import claims

SCHEMA = """
CREATE TABLE entries(id INTEGER PRIMARY KEY, lemma TEXT, spelling TEXT, pos TEXT,
 gloss_lang TEXT, ipa TEXT, senses_json TEXT);
CREATE TABLE dict_relations(form TEXT, lemma TEXT, pos TEXT, kind TEXT,
 source_id INTEGER, slot INTEGER, ipa TEXT);
"""


def project(args):
    lang, root, dest = args
    path = dest / (lang + ".partial")
    path.touch(exist_ok=False)
    db = sqlite3.connect(path)
    configure(db)
    db.executescript(SCHEMA)
    src = sqlite3.connect(
        (root / (lang + ".sqlite")).resolve().as_uri() + "?immutable=1", uri=True
    )
    entries = []
    links = []

    def flush():
        db.executemany("insert into entries values(?,?,?,?,?,?,?)", entries)
        db.executemany("insert into dict_relations values(?,?,?,?,?,?,?)", links)
        entries.clear()
        links.clear()
        db.commit()

    for row in src.execute(
        "SELECT id,edition,spelling,lemma,pos,senses,forms,sounds,tags FROM dict_evidence ORDER BY id"
    ):
        uid, ed, word, lemma, pos, senses, forms, sounds, tags = row
        if not lemma or not pos:
            continue
        defs, ipa, relations = claims(
            ed, lang, word, pos, loads(senses), loads(forms), loads(sounds), loads(tags)
        )
        if defs:
            entries.append((uid, lemma, word, pos, ed, ipa, dump(defs)))
        links.extend(
            (form, target, pos, kind, uid, slot, sound)
            for form, target, kind, slot, sound in relations
        )
        if uid % 10000 == 0:
            flush()
    flush()
    print("indexing", lang, flush=True)
    db.execute("CREATE INDEX relations_lookup ON dict_relations(form,lemma)")
    db.execute("CREATE INDEX entries_lookup ON entries(lemma,pos)")
    db.close()
    src.close()
    path.rename(dest / (lang + ".sqlite"))
    print("classified", lang, flush=True)


def project_all(root, dest):
    dest.mkdir(exist_ok=False)
    with ProcessPoolExecutor(max_workers=5) as pool:
        list(pool.map(project, [(l, root, dest) for l in LANGS]))


if __name__ == "__main__":
    import sys

    project_all(*map(Path, sys.argv[1:]))
