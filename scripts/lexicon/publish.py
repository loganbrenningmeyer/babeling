"""Produce a fresh, reader-compatible SQLite snapshot, gated on integrity and regression cases."""

import csv
import json
import sqlite3
from pathlib import Path

from .evidence import configure
from .policy import NOTICE
from .stage import LANGS, checksum

HERE = Path(__file__).parent
SCHEMA = """
PRAGMA user_version=3;
CREATE TABLE dict_entries(
 lang TEXT,lemma TEXT,pos TEXT,gloss_lang TEXT,source_id INTEGER,spelling TEXT NOT NULL,
 ipa TEXT,senses_json TEXT NOT NULL, PRIMARY KEY(lang,lemma,pos,gloss_lang,source_id)) WITHOUT ROWID;
CREATE TABLE dict_form_entries(
 lang TEXT,form TEXT,lemma TEXT,pos TEXT,ipa TEXT,
 PRIMARY KEY(lang,form,lemma,pos)) WITHOUT ROWID;
CREATE VIEW dict_forms AS SELECT DISTINCT lang,form,lemma FROM dict_form_entries;
CREATE TABLE manifest (data TEXT NOT NULL);
"""


def clean_examples(db):
    # The extracts also occasionally put editor prompts in the example array.
    for lang, lemma, pos, edition, uid, raw in db.execute(
        "SELECT lang,lemma,pos,gloss_lang,source_id,senses_json FROM dict_entries WHERE instr(senses_json,'Définition manquante') OR instr(senses_json,'definizione mancante')"
    ).fetchall():
        senses = json.loads(raw)
        for sense in senses:
            if NOTICE.search(sense["gloss"]):
                raise ValueError((lang, lemma, uid))
            clean = [
                (i, x) for i, x in enumerate(sense["examples"]) if not NOTICE.search(x)
            ]
            if len(clean) != len(sense["examples"]):
                sense["example_indices"] = [i for i, _ in clean]
                sense["examples"] = [x for _, x in clean]
        db.execute(
            "UPDATE dict_entries SET senses_json=? WHERE lang=? AND lemma=? AND pos=? AND gloss_lang=? AND source_id=?",
            (json.dumps(senses, ensure_ascii=False), lang, lemma, pos, edition, uid),
        )


def fixtures(db):
    with (HERE / "checks.csv").open() as f:
        for item in csv.DictReader(f):
            match = db.execute(
                "SELECT 1 FROM dict_forms WHERE lang=? AND form=? AND lemma=?",
                (item["language"], item["form"], item["lemma"]),
            ).fetchone()
            if bool(match) != (item["expected"] == "keep"):
                raise ValueError(item)
    for lang, word, pos in [("en", "lead", "verb"), ("en", "polish", "noun")]:
        rows = db.execute(
            "select distinct ipa from dict_entries where lang=? and lemma=? and pos=? and gloss_lang=? and ipa is not null",
            (lang, word, pos, "en"),
        ).fetchall()
        if len(rows) < 2:
            raise ValueError((word, rows))


def publish(root):
    target = root / "definitions.sqlite"
    if target.exists():
        raise FileExistsError(target)
    stage = target.with_suffix(".sqlite.partial")
    stage.touch(exist_ok=False)
    db = sqlite3.connect(stage)
    configure(db)
    db.executescript(SCHEMA)
    report = {
        "sources": json.loads((root / "evidence/sources.json").read_text()),
        "languages": {},
        "compiler": {p.name: checksum(p) for p in sorted(HERE.glob("*.py"))},
        "checks_sha256": checksum(HERE / "checks.csv"),
        "sqlite": sqlite3.sqlite_version,
    }
    for lang in sorted(LANGS):
        for name, sub in [("records", "classified"), ("mappings", "final-links")]:
            db.execute(f"ATTACH ? AS {name}", (str(root / sub / (lang + ".sqlite")),))
        entries = db.execute(
            """INSERT INTO dict_entries SELECT ?,lemma,pos,gloss_lang,id,spelling,ipa,senses_json
         FROM records.entries ORDER BY lemma,pos,gloss_lang,id""",
            (lang,),
        ).rowcount
        links = db.execute(
            "INSERT INTO dict_form_entries SELECT ?,form,lemma,pos,ipa FROM mappings.links",
            (lang,),
        ).rowcount
        db.commit()
        db.execute("DETACH records")
        db.execute("DETACH mappings")
        print("compiled", lang, entries, links, flush=True)
        if (
            not entries
            or not links
            or links
            != json.loads((root / "final-links" / (lang + ".json")).read_text())[
                "links"
            ]
        ):
            raise ValueError(lang)
        report["languages"][lang] = {
            "entries": entries,
            "form_records": links,
            "classification": json.loads(
                (root / "final-links" / (lang + ".json")).read_text()
            ),
        }
    # Separate small covering index avoids walking bulky sense records while browsing.
    db.execute("CREATE INDEX browse ON dict_entries(lang,lemma)")
    db.execute("INSERT INTO manifest VALUES(?)", (json.dumps(report),))
    db.commit()
    clean_examples(db)
    db.commit()
    fixtures(db)
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("integrity check failed")
    db.close()
    report.update(bytes=stage.stat().st_size, sha256=checksum(stage))
    (root / "manifest.json").write_text(json.dumps(report, indent=2))
    target.hardlink_to(stage)
    stage.unlink()
    print("verified", target, report["bytes"])


if __name__ == "__main__":
    import sys

    publish(Path(sys.argv[1]))
