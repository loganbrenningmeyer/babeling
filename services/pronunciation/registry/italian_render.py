"""Stage Italian patches only against the exact private B.4 manifests audited by quality.py."""

import json
import os
import sqlite3
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import quality
from italian_recovery import LIVE, ROOT, p, readonly

FAILURES = {"mfa_unmapped", "mfa_missing_output", "mfa_extra_tokens"}
PATCH = ROOT / "verified_patches"


class ReadOnlyProvider(p.mfa_provider.Provider):
    def __init__(self):
        self.db = readonly(ROOT / "mfa345.db")


def classify(row, results, fresh, media_root=ROOT):
    # The auditor uses one media root. Select a root per digest in this
    # isolated process and always restore the auditor, including on failure.
    original = quality.media
    original_root = quality.ROOT

    def media(c):
        quality.ROOT = media_root if c["sha"] in fresh else LIVE
        return original(c)

    quality.media = media
    try:
        return quality.classify(row, results)
    finally:
        quality.media = original
        quality.ROOT = original_root


def init(media_root=ROOT):
    stores = {}
    for c in ("original", "sentence-v1"):
        db = readonly(p.HOME / (c + ".db"))
        stores[c] = Path(
            db.execute("select value from meta where key='store'").fetchone()[0]
        )
    p.init_words(stores, media_root)
    p.db = sqlite3.connect(":memory:")
    p.db.execute("create table clip(id text primary key,body text)")
    p.texts = {}
    p.recipe = "italian-keyed-v1"
    p.provider = ReadOnlyProvider()
    global receipts
    receipts = {c: readonly(p.HOME / (c + ".db")) for c in stores}
    quality.ROOT = ROOT


def process(data, *, patches=PATCH, align=p.aligned_items):
    batch, page, manifest, row, old, position = data
    par = row["location"][3]
    path = LIVE / batch / (p.catalog.key(*page) + ".json")
    patch = patches / (p.catalog.key(batch, page, manifest, par) + ".json")
    if patch.exists():
        return "already staged"
    raw = path.read_bytes()
    p.require(p.digest(raw) == manifest, "manifest changed")
    body = json.loads(raw)
    p.require(
        body["page"] == page
        and row["location"] == [page[0], page[3], page[1], par]
        and row["voice"] == page[2],
        "page drift",
    )
    results = body["rows"][position]
    n = len(row["words"])
    entries = row["sentences"] + [row["paragraph"]]
    changes = {}
    for i, (item, before) in enumerate(zip(entries, results[n:], strict=True)):
        if before.get("hold") not in FAILURES:
            continue
        ref = p.candidate(item)
        p.require(ref, "missing source")
        c, j, h = ref
        match = (
            receipts[c]
            .execute(
                """select u.text from jobs j join units u on j.unit=u.id
             where j.id=? and j.sha=? and j.voice=? and j.attempt<2 and j.state='accepted'""",
                (j, h, page[2]),
            )
            .fetchone()
        )
        p.require(match, "receipt mismatch")
        p.texts[ref] = match[0]
        p.voices[ref] = page[2]
        record = p.provider.get(h, page[2], match[0])
        if not record:
            return "pending"
        changes[i] = before["hold"]
    if not changes:
        return "no direct hit"
    reasons = {}
    targets = {p.candidate(entries[i]) for i in changes}
    subset = [
        item if p.candidate(item) in targets else {"state": "blocked"}
        for item in entries
    ]
    clips = align(dict(row, sentences=subset[:-1], paragraph=subset[-1]), reasons)
    for i in changes:
        if i in clips:
            results[n + i] = {"clips": [clips[i]]}
    current = classify(row, results, {clip["sha"] for clip in clips.values()}, p.OUT)
    decisions = current["sentence"] + current["paragraph"]
    baseline = old["sentence"] + old["paragraph"]
    report = []
    for i, (prev, new) in enumerate(zip(baseline, decisions, strict=True)):
        p.require(prev[:2] == new[:2], "token drift")
        if i not in changes:
            p.require(prev == new, "unrelated decision changed")
            continue
        p.require(prev[3] == changes[i], "audit drift")
        verified = new[2] == "verified"
        report.append(
            {
                "index": n + i,
                "mode": "paragraph" if i == len(entries) - 1 else "sentence",
                "previous": prev,
                "decision": new,
                "reason": new[3] if verified else reasons.get(i, new[3]),
                "clip": clips[i] if verified else None,
            }
        )
    tmp = patch.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(
            {
                "batch": batch,
                "page": page,
                "par": par,
                "position": position,
                "manifest": manifest,
                "changes": report,
            }
        )
    )
    tmp.replace(patch)
    return "processed"


def inputs():
    return list(
        p.query("""select json_build_array(q.batch,json_build_array(q.book,q.lang,q.voice,q.page),
          q.manifest,s.mapping,q.decisions,
          (select count(*) from audio_selection a where a.batch=q.batch and a.book=q.book
           and a.lang=q.lang and a.voice=q.voice and a.page=q.page and a.par<q.par))
          from audio_quality q join audio_current_selection s using(batch,book,lang,voice,page,par)
          where q.lang='it' and q.policy='mfa-only-dual-v2'
          and q.counts::text ~ 'mfa_(unmapped|extra_tokens|missing_output)'""")
    )


def main():
    os.umask(0o077)
    PATCH.mkdir(exist_ok=True)
    rows = inputs()
    with ProcessPoolExecutor(3, initializer=init) as pool:
        print(Counter(pool.map(process, rows, chunksize=10)))


if __name__ == "__main__":
    main()
