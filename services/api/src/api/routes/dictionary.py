"""Read-only dictionary inspector for local development."""

import json
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Literal

from babeling_nlp import define
from api.routes.reader_dictionary import SUPPORTED, reader_preview
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/dictionary")
WORK = Path(__file__).resolve().parents[5] / "work"
PAGE_SIZE = 20
Source = Literal["reader", "improved"]
router.post("/reader-preview")(reader_preview)


def improved_build():
    return WORK / "lexicon-v3-final" / "definitions.sqlite"


def database(source: Source):
    if source == "improved":
        if not improved_build().is_file():
            raise HTTPException(503, "The verified dictionary is not installed.")
        return improved_build().resolve()
    if not define.DB_PATH.is_file():
        raise HTTPException(503, "Reader dictionary unavailable.")
    return define.DB_PATH.resolve()


def connect(path):
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True))


@lru_cache(maxsize=4)
def languages(path, modified):
    # Seek from one language to the next using the leading column of the index.
    with connect(path) as db:
        return [
            code
            for (code,) in db.execute("""
            WITH RECURSIVE codes(code) AS (
              SELECT min(lang) FROM dict_entries
              UNION ALL
              SELECT (SELECT min(lang) FROM dict_entries WHERE lang > code)
              FROM codes WHERE code IS NOT NULL
            ) SELECT code FROM codes WHERE code IS NOT NULL
        """)
        ]


@router.get("/sources")
def sources(source: Source = "reader"):
    path = database(source)
    return {
        "reader": "lexicon-v3-final" if define.DB_PATH == improved_build().resolve() else define.DB_PATH.name,
        "improved": improved_build().is_file(),
        "languages": languages(path, path.stat().st_mtime_ns),
    }


def headwords(db, lang, prefix, page):
    # A literal range keeps apostrophes, %, _ and accented letters searchable.
    where = "lang=?"
    params = [lang]
    if prefix:
        where += " AND lemma>=?"
        params.append(prefix)
        for i in reversed(range(len(prefix))):
            code = ord(prefix[i])
            if code < 0x10FFFF:
                where += " AND lemma<?"
                params.append(prefix[:i] + chr(0xE000 if code == 0xD7FF else code + 1))
                break
    rows = db.execute(
        f"""SELECT DISTINCT lemma FROM dict_entries WHERE {where}
                          ORDER BY lemma LIMIT ? OFFSET ?""",
        [*params, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE],
    )
    return [lemma for (lemma,) in rows]


def enrich(lang, word, entries, forms):
    root = improved_build().parent
    with connect(root / "evidence" / f"{lang}.sqlite") as source:
        unindexed = []
        included = {entry["sourceId"] for entry in entries}
        for uid, spelling, pos, edition, line, senses in source.execute(
            "SELECT id,spelling,pos,edition,line,senses FROM dict_evidence WHERE lemma=?",
            (word,),
        ):
            if uid not in included:
                unindexed.append(
                    {
                        "spelling": spelling,
                        "pos": pos,
                        "edition": edition,
                        "line": line,
                        "glosses": [
                            sense.get("glosses", []) for sense in json.loads(senses)
                        ],
                    }
                )
        for entry in entries:
            line, sounds, senses = source.execute(
                "SELECT line,sounds,senses FROM dict_evidence WHERE id=?",
                (entry["sourceId"],),
            ).fetchone()
            entry["line"] = line
            entry["sounds"] = [s for s in json.loads(sounds) if s.get("ipa")]
            raw = json.loads(senses)
            for sense in entry["senses"]:
                original = raw[sense["ordinal"]]
                sense["path"] = original["glosses"]
                sense["translations"] = [
                    e.get("translation")
                    for e in original.get("examples", [])
                    if e.get("text")
                ]
                if "example_indices" in sense:
                    sense["translations"] = [
                        sense["translations"][i] for i in sense["example_indices"]
                    ]
    with connect(root / "final-links" / f"{lang}.sqlite") as links:
        paths = {
            (lemma, pos): via
            for lemma, pos, via in links.execute(
                "SELECT lemma,pos,via FROM links WHERE form=?", (word,)
            )
        }
        for f in forms:
            f["via"] = paths.get((f["lemma"], f["pos"]))
    with connect(root / "classified" / f"{lang}.sqlite") as classified:
        # Report raw evidence categories, not a sum of rejected lemmas.
        related = [
            {"lemma": lemma, "kind": kind}
            for lemma, kind in classified.execute(
                """SELECT DISTINCT lemma,kind FROM dict_relations WHERE form=?
                   AND kind IN ('derivative','counterpart','alias only') ORDER BY lemma LIMIT 20""",
                (word,),
            )
        ]
        return (
            unindexed,
            related,
            dict(
                classified.execute(
                    """
            SELECT CASE kind WHEN 'foreign check' THEN 'translation risk' ELSE kind END,count(*) FROM dict_relations
            WHERE form=? AND kind NOT IN ('explicit','table','variant','self')
            GROUP BY kind""",
                    (word,),
                )
            ),
        )


def inspect_word(db, lang, word, reference, path_is_improved):
    spelling = word
    word = word.lower()
    cur = db.cursor()
    lemmas = define.get_lemmas(word, lang, cur)
    candidates = define.lookup_candidates(cur, spelling, lang)
    forms = [
        {"lemma": lemma, "pos": pos, "ipa": ipa}
        for lemma, pos, ipa in db.execute(
            """
        SELECT f.lemma, e.pos, e.ipa FROM dict_forms f LEFT JOIN dict_form_entries e
          USING (lang, form, lemma) WHERE f.lang=? AND f.form=? ORDER BY f.lemma, e.pos
    """,
            (lang, word),
        )
    ]
    # A spelling can have multiple records even within one edition and POS.
    rows = db.execute(
        f"""
        SELECT lemma,pos,gloss_lang,ipa,senses_json,spelling,source_id FROM dict_entries
        WHERE lang=? AND lemma IN ({",".join("?" for _ in lemmas)})
    """,
        [lang, *lemmas],
    )
    entries = [
        {
            "lemma": base,
            "pos": pos,
            "edition": edition,
            "ipa": ipa,
            "senses": json.loads(senses),
            "spelling": spelling,
            "sourceId": source_id,
        }
        for base, pos, edition, ipa, senses, spelling, source_id in rows
    ]
    linked = {(f["lemma"], f["pos"]) for f in forms}
    for entry in entries:
        entry["otherPos"] = (
            entry["lemma"] != word
            and (entry["lemma"], entry["pos"]) not in linked
        )
    entries.sort(
        key=lambda e: (e["edition"] != reference, e["otherPos"], e["lemma"] != word)
    )
    unindexed, related, reasons = [], [], {}
    if path_is_improved and lang in SUPPORTED and (improved_build().parent / "evidence" / f"{lang}.sqlite").is_file():
        unindexed, related, reasons = enrich(lang, word, entries, forms)
    return {
        "word": spelling,
        "forms": forms,
        "entries": entries,
        "exclusions": reasons,
        "unindexed": unindexed,
        "related": related,
        "preview": define.dictionary_preview(candidates, reference),
        "candidates": define.prompt_candidates(define.model_candidates(candidates, reference)),
    }


@router.get("")
def browse(
    lang: str = Query("fr", min_length=1, max_length=48),
    reference: str = Query("en", min_length=1, max_length=16),
    prefix: str = Query("", max_length=256),
    word: str = Query("", max_length=512),
    page: int = Query(1, ge=1, le=1000000),
    source: Source = "reader",
    view: Literal["word", "page"] = "word",
):
    path = database(source)
    with connect(path) as db:
        words = headwords(db, lang, prefix.lower(), page)
        selected = word or next(iter(words), "")
        items = words[:PAGE_SIZE] if view == "page" else []
        if selected and selected not in items:
            items.insert(0, selected)
        return {
            "words": words[:PAGE_SIZE],
            "more": len(words) > PAGE_SIZE,
            "page": page,
            "lookups": [inspect_word(db, lang, item, reference, path == improved_build().resolve()) for item in items],
        }
