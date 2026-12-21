"""Immutable source records. Line numbers are one-based; JSON array positions are zero-based."""

import json
import sqlite3
import unicodedata
from pathlib import Path

from .stage import LANGS, checksum, gzip

try:
    import orjson

    loads = orjson.loads

    def dump(value):
        return orjson.dumps(value).decode()
except ImportError:
    loads = json.loads

    def dump(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


SCHEMA = """
CREATE TABLE dict_evidence(
 id INTEGER PRIMARY KEY, edition TEXT NOT NULL, line INTEGER NOT NULL,
 spelling TEXT NOT NULL, lemma TEXT NOT NULL, pos TEXT NOT NULL,
 etymology TEXT, tags TEXT, sounds TEXT, forms TEXT, senses TEXT);
CREATE INDEX evidence_word ON dict_evidence(lemma);
CREATE VIEW dict_senses AS
 SELECT e.id AS source_id, s.key AS ordinal, s.value AS sense,
 json_extract(s.value,'$.glosses') AS gloss_path FROM dict_evidence e, json_each(e.senses) s;
CREATE VIEW dict_examples AS
 SELECT s.source_id, s.ordinal AS sense_id,x.key AS ordinal,x.value AS example,
 json_extract(x.value,'$.text') AS text,json_extract(x.value,'$.translation') AS translation
 FROM dict_senses s,json_each(s.sense,'$.examples') x;
CREATE VIEW dict_pronunciations AS
 SELECT e.id AS source_id, e.spelling, s.key AS ordinal, s.value AS sound
 FROM dict_evidence e,json_each(e.sounds) s WHERE json_extract(s.value,'$.ipa') IS NOT NULL
 UNION ALL
 SELECT e.id,json_extract(f.value,'$.form'),f.key,f.value FROM dict_evidence e,json_each(e.forms) f
 WHERE json_extract(f.value,'$.ipa') IS NOT NULL OR json_extract(f.value,'$.ipas') IS NOT NULL;
"""


def norm(text):
    return unicodedata.normalize("NFC", text.strip().lower())


def configure(db):
    # Only for disposable build files, never a live dictionary.
    db.executescript(
        "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-160000; PRAGMA temp_store=FILE;"
    )


def row(edition, line, d):
    word = d.get("word") or ""
    # Keep every gloss, label, form, citation and example with its source record.
    return (
        edition,
        line,
        word,
        norm(word),
        d.get("pos") or "",
        dump(
            {
                k: v
                for k, v in d.items()
                if k.startswith("etymology") and k != "etymology_templates"
            }
        ),
        dump(d.get("tags", [])),
        dump(d.get("sounds", [])),
        dump(d.get("forms", [])),
        dump(d.get("senses", [])),
    )


def extract(args, *, editions=None):
    lang, root, dest = args
    temp = dest / (lang + ".partial")
    temp.touch(exist_ok=False)
    db = sqlite3.connect(temp)
    configure(db)
    # Build the secondary index once, after bulk loading.
    table, index = SCHEMA.split("CREATE INDEX", 1)
    db.executescript(table)
    counts = {}
    for edition in sorted(LANGS if editions is None else editions):
        path = root / edition / (lang + ".gz")
        meta = json.loads((path.parent / "manifest.json").read_text())
        if checksum(path) != meta["parts"][lang]:
            raise ValueError(f"Altered input {path}")

        def records(path=path, edition=edition):
            with gzip.open(path, "rb") as f:
                for raw in f:
                    line, data = raw.split(b"\t", 1)
                    d = loads(data)
                    if d["lang_code"] != lang:
                        raise ValueError(path)
                    yield row(edition, int(line), d)

        count = db.executemany(
            "INSERT INTO dict_evidence VALUES (NULL,?,?,?,?,?,?,?,?,?,?)", records()
        ).rowcount
        if count != meta["counts"][lang]:
            raise ValueError((lang, edition, count))
        counts[edition] = count
        db.commit()
        print("source", lang, edition, count, flush=True)
    db.executescript("CREATE INDEX" + index)
    db.close()
    temp.rename(dest / (lang + ".sqlite"))
    return counts


if __name__ == "__main__":
    import sys
    from concurrent.futures import ProcessPoolExecutor

    root, dest = map(Path, sys.argv[1:])
    dest.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=5) as pool:
        counts = dict(zip(LANGS, pool.map(extract, [(l, root, dest) for l in LANGS])))
    (dest / "sources.json").write_text(
        json.dumps(
            {k: json.loads((root / k / "manifest.json").read_text()) for k in LANGS},
            indent=2,
        )
    )
