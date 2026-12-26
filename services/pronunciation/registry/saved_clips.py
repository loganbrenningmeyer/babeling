"""Saved B.4 and follow-up clips for the local Listen preview. Reads finished output only.

Build the index once the follow-up has finished:
    python3 saved_clips.py [follow-up run, default "words"]

Deleting consolidated/preview-saved/ turns saved playback off.
"""

import json
import os
import sqlite3
import sys
from contextlib import closing

import catalog
from select_audio import HOME, digest, require
from selection_store import query

INDEX = HOME / "preview-saved/index.db"
LIVE = HOME / "mfa-only"
# Recovered clips rejected by ear: (book, voice, page, paragraph, item index).
REJECTED = {("arsene-lupin-gentleman-cambrioleur", "deDEm-v1", 11, 7, 7)}


def build(run):
    """Index every recovered clip, keeping the newest complete set."""
    source = HOME / "followup" / run / "patches.jsonl"
    require((source.parent / "report.json").is_file(), "follow-up has not finished")
    INDEX.parent.mkdir(mode=0o700, exist_ok=True)
    draft = INDEX.with_suffix(".tmp")
    draft.unlink(missing_ok=True)
    count = 0
    with closing(sqlite3.connect(draft)) as db, db, source.open() as lines:
        db.execute("create table clip(id text primary key,body text)")
        for line in lines:
            record = json.loads(line)
            book, _, voice, page = record["page"]
            for change in record.get("changes", []):
                key = (book, voice, page, record["par"], change["index"])
                if not change["recovered"] or key in REJECTED:
                    continue
                db.execute(
                    "insert into clip values(?,?)",
                    (json.dumps([record["batch"], *key]), json.dumps(change["clips"])),
                )
                count += 1
    draft.replace(INDEX)
    print(count, "recovered clips indexed from", run)


def find(batch, location, voice, position, index):
    """Clips for one item of a paragraph, or None to render it the usual way.

    position is the paragraph's row on its page. index counts words, then
    sentences, then the paragraph.
    """
    if not INDEX.is_file():
        return None
    book, page, lang, par = location
    require(
        all(str(v).replace("-", "").replace("_", "").isalnum() for v in (batch, book, lang, voice)),
        "Invalid key",
    )
    with closing(sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)) as db:
        hit = db.execute(
            "select body from clip where id=?",
            (json.dumps([batch, book, voice, page, par, index]),),
        ).fetchone()
    if hit:
        clips = json.loads(hit[0])
        roots = [HOME / "followup/words", HOME / "followup/full", LIVE]
    else:
        clips = verified(batch, book, lang, voice, int(page), int(par), position, index)
        roots = [LIVE]
    if not clips:
        return None
    found = []
    for clip in clips:
        sha = clip["sha"]
        root = next(
            (r for r in roots if (r / "media" / sha[:2] / (sha + ".m4a")).is_file()), None
        )
        if root is None:
            return None
        found.append(dict(clip, root=str(root)))
    return found


def verified(batch, book, lang, voice, page, par, position, index):
    """Clips the finished run verified. Held items return None."""
    rows = list(
        query(f"""select json_build_array(manifest,decisions) from audio_quality
          where batch='{batch}' and book='{book}' and lang='{lang}' and voice='{voice}'
          and page={page} and par={par} and policy='mfa-only-dual-v2'""")
    )
    if not rows:
        return None
    manifest, decisions = rows[0]
    items = decisions["word"] + decisions["sentence"] + decisions["paragraph"]
    if items[index][2] != "verified":
        return None
    path = LIVE / batch / (catalog.key(book, lang, voice, page) + ".json")
    raw = path.read_bytes()
    if digest(raw) != manifest:
        return None
    return json.loads(raw)["rows"][position][index].get("clips")


if __name__ == "__main__":
    os.umask(0o077)
    build(sys.argv[1] if len(sys.argv) > 1 else "words")
