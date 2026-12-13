"""Replay reviewed decisions into a new local V3 candidate, never the live reader."""

import hashlib
import json
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from .publish import fixtures
from .review_glosses import BUILD

KEY = "lang=? AND lemma=? AND pos=? AND gloss_lang=? AND source_id=?"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def edit(senses, decisions):
    output = []
    seen = set()
    for s in senses:
        ordinal = s["ordinal"]
        if ordinal in decisions:
            item = decisions[ordinal]
            if s["gloss"] != item["gloss"] or ordinal in seen:
                raise ValueError("Stale or repeated sense")
            seen.add(ordinal)
            action = item["action"]
            if action == "suppress":
                continue
            if action == "replace":
                t = item["replacement"]
                if not t or not t.strip() or t == s["gloss"]:
                    raise ValueError(item)
                s = {**s, "gloss": t}
            elif action not in ("keep", "review"):
                raise ValueError(action)
        output.append(s)
    if seen != decisions.keys():
        raise ValueError("Unknown ordinal")
    return output


def apply(db, rows):
    edits = defaultdict(dict)
    for x in rows:
        key = tuple(x[k] for k in ("lang", "lemma", "pos", "gloss_lang", "source_id"))
        if x["ordinal"] in edits[key]:
            raise ValueError("Duplicate decision")
        edits[key][x["ordinal"]] = x
    expected = {}
    removed = Counter()
    emptied = set()
    for key, decisions in edits.items():
        raw, spelling = db.execute(
            f"SELECT senses_json,spelling FROM dict_entries WHERE {KEY}", key
        ).fetchone()
        if any(x["spelling"] != spelling for x in decisions.values()):
            raise ValueError(key)
        before = json.loads(raw)
        after = edit(before, decisions)
        expected[key] = after
        if after == before:
            continue
        if after:
            db.execute(
                f"UPDATE dict_entries SET senses_json=? WHERE {KEY}",
                (json.dumps(after, ensure_ascii=False, separators=(",", ":")), *key),
            )
        else:
            db.execute(f"DELETE FROM dict_entries WHERE {KEY}", key)
            removed[key[0]] += 1
            emptied.add(key[:4])
    for key, after in expected.items():
        actual = db.execute(
            f"SELECT senses_json FROM dict_entries WHERE {KEY}", key
        ).fetchone()
        if (json.loads(actual[0]) if actual else []) != after:
            raise ValueError(key)
    gaps = [
        key
        for key in sorted(emptied)
        if not db.execute(
            "SELECT 1 FROM dict_entries WHERE lang=? AND lemma=? AND pos=? AND gloss_lang=?",
            key,
        ).fetchone()
    ]
    return removed, gaps


def prune_unreachable(db, gaps):
    """Prune only form targets lost in this patch. Adjectives can route to verbs."""
    db.execute(
        "CREATE TEMP TABLE lost(lang,lemma,pos, PRIMARY KEY(lang,lemma,pos)) WITHOUT ROWID"
    )
    db.executemany("INSERT OR IGNORE INTO lost VALUES (?,?,?)", [x[:3] for x in gaps])
    lost = db.execute("""
      SELECT f.lang,f.form,f.lemma,f.pos,f.ipa FROM dict_form_entries f
      CROSS JOIN lost g ON g.lang=f.lang AND g.lemma=f.lemma
        AND (g.pos=f.pos OR (f.pos='adj' AND g.pos='verb'))
      WHERE NOT EXISTS (SELECT 1 FROM dict_entries d
        WHERE f.lang=d.lang AND f.lemma=d.lemma AND
        (d.pos=f.pos OR (f.pos='adj' AND d.pos='verb')))
    """).fetchall()
    db.executemany(
        "DELETE FROM dict_form_entries WHERE lang=? AND form=? AND lemma=? AND pos=?",
        [x[:4] for x in lost],
    )
    return lost


def build(source, decisions, out):
    if digest(source) != BUILD:
        raise ValueError("Wrong source build")
    rows = list(map(json.loads, decisions.read_text().splitlines()))
    out.mkdir(parents=True, exist_ok=True)
    target = out / "definitions.sqlite"
    if target.exists():
        raise FileExistsError(target)
    temp = target.with_suffix(".partial")
    with source.open("rb") as src, temp.open("xb") as dest:
        shutil.copyfileobj(src, dest, 1024 * 1024)
    with closing(sqlite3.connect(temp)) as db, db:
        db.execute("PRAGMA cache_size=-128000")
        removed, gaps = apply(db, rows)
        report = json.loads(db.execute("SELECT data FROM manifest").fetchone()[0])
        for lang, n in removed.items():
            report["languages"][lang]["entries"] -= n
        lost = prune_unreachable(db, gaps)
        for lang, n in Counter(x[0] for x in lost).items():
            report["languages"][lang]["form_records"] -= n
        report["local_review"] = {
            "lost_form_links": len(lost),
            "parent": BUILD,
            "decisions": digest(decisions),
            "actions": Counter(x["action"] for x in rows),
            "missing_direct_pos_pairs": len(gaps),
            "removed_entries": removed,
        }
        db.execute("UPDATE manifest SET data=?", (json.dumps(report),))
        fixtures(db)
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity failure")
    target.hardlink_to(temp)
    temp.unlink()
    report.update(sha256=digest(target), bytes=target.stat().st_size)
    (out / "manifest.json").write_text(json.dumps(report, indent=2))
    (out / "gaps.json").write_text(json.dumps(gaps, ensure_ascii=False, indent=2))
    (out / "removed-links.json").write_text(
        json.dumps(lost, ensure_ascii=False, indent=2)
    )
    print(report["local_review"])


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
