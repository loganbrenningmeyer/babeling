"""Render an explicitly selected reader sentence on the staged PC only."""

import json
import sqlite3
from contextlib import closing

import arabic
import expansion

from .attempts import dispatch
from .independent import policy
from .rehearse import render_jobs
from .reuse import key, lookup, profiles

WARM = {
    "pt": "Era uma tarde tranquila.",
    "ko": "오늘은 날씨가 좋습니다.",
    "ja": "今日は良い天気です。",
    "ar": "كَانَ الْجَوُّ جَمِيلًا فِي الصَّبَاحِ.",
}


def selected(db, info, lang, loc, probe=False):
    row = db.execute(
        "select mode,binding,probe from sentence where lang=? and location=?",
        (lang, loc),
    ).fetchone()
    if not row or row[0] not in ("direct", "pieces"):
        raise ValueError("No renderable sentence")
    if not probe and (not row[1] or row[2]):
        raise ValueError("Requires reader binding or explicit rehearsal")
    voices = info["profiles"][lang]
    ids = []
    counts = []
    for voice, profile in voices.items():
        rows = db.execute(
            """select ordinal,id,lookup,prompt,target,alternate from member m
          join request r on r.id=m.request and r.lang=m.lang
          where m.lang=? and m.location=? and r.voice=? and r.kind='passage' order by ordinal""",
            (lang, loc, voice),
        ).fetchall()
        counts.append(len(rows))
        for index, (ordinal, i, k, text, target, alt) in enumerate(rows):
            unit = {"spoken": text, "target": target, "alternate": alt}
            if ordinal != index or lookup(lang, voice, profile, "passage", unit) != k:
                raise ValueError("Request drift")
            ids.append(i)
    if (
        len(set(counts)) != 1
        or not counts[0]
        or (row[0] == "direct") != (counts[0] == 1)
        or (row[0] == "pieces" and lang != "ar")
    ):
        raise ValueError("Incomplete sentence plan")
    return list(dict.fromkeys(ids))


def render(home, lang, loc, probe=False):
    if lang not in WARM or not loc:
        raise ValueError("Specify --lang and --location")
    with closing(
        sqlite3.connect((home / "queue.db").as_uri() + "?mode=rw", uri=True)
    ) as db:
        info = json.loads(
            db.execute("select value from meta where name='manifest'").fetchone()[0]
        )
        if (
            key(info) != home.name
            or info["stage"] != "4I"
            or info["policy"] != policy()
            or json.loads(json.dumps(profiles(lang))) != info["profiles"][lang]
        ):
            raise ValueError("Rebuild after policy or profile change")
        ids = selected(db, info, lang, loc, probe)

        def next_job():
            for i in ids:
                if db.execute("select state from request where id=?", (i,)).fetchone()[
                    0
                ] in ("leased", "candidate", "retry"):
                    return dispatch(db, i)
            return {"stop": True}

        if next_job().get("stop"):
            if any(
                db.execute("select state from request where id=?", (i,)).fetchone()[0]
                != "review"
                for i in ids
            ):
                raise ValueError("Quarantined sentence")
            return
        v = next(iter(info["profiles"][lang]))
        warm = {
            "id": "control",
            "kind": "passage",
            "items": [[v, "warm", v, WARM[lang]]],
            "seed": 14713,
        }
        refs = arabic.references() if lang == "ar" else expansion.references(lang)
        render_jobs(
            db, home, "ar" if lang == "ar" else "qwen", info, refs, warm, next_job
        )
        states = [
            db.execute("select state from request where id=?", (i,)).fetchone()[0]
            for i in ids
        ]
        if any(s != "review" for s in states):
            raise RuntimeError(f"Unfinished or quarantined: {states}")
