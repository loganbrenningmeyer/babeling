"""Private, bounded hold replay. No changes to B.4 receipts, selections or caches."""

import argparse
import gzip
import json
import os
import sqlite3
from collections import defaultdict
from pathlib import Path

import process_selection as p
from mfa_words import key

LIVE = p.HOME / "mfa-only"


def readonly(path):
    return sqlite3.connect(path.as_uri() + "?mode=ro", timeout=1, uri=True)


def classify(rows):
    owners = defaultdict(set)
    for r in rows:
        owners[r["voice"], key(r["text"])].add(r["master"])
    for r in rows:
        observed = key("".join(w for _, _, w in r["intervals"]))
        if not observed:
            reason = "empty"
        elif observed == key(r["text"]):
            reason = "check_segmentation"
        elif owners.get((r["voice"], observed)):
            reason = "other_transcript"
        else:
            reason = "different_text"
        yield dict(r, diagnosis=reason)


def retry(root, stores, limit):
    rows = list(map(json.loads, (LIVE / "alignment-failures.jsonl").open()))
    provider = p.mfa_provider.Provider(root, stores)
    used = 0
    with (root / "diagnosis.jsonl").open("x") as report:
        for r in classify(rows):
            h, v, t = r["master"], r["voice"], r["text"]
            result = {k: r[k] for k in ("master", "voice", "reason", "diagnosis")}
            if used < limit and r["diagnosis"] == "other_transcript":
                campaign = next(
                    c
                    for c, d in stores.items()
                    if (d / h[:2] / h[2:4] / (h + ".flac")).exists()
                )
                # One master per corpus. Never transplant marks by transcript.
                hashes, data = p.mfa_provider.remote(
                    [((campaign, None, h), v, t)],
                    stores,
                    p.mfa_provider.MODELS[v[:4]],
                    "local",
                )
                with provider.db:
                    provider.save(
                        h, v, t, data.get(h, []), json.dumps(hashes, sort_keys=True)
                    )
                result["mapped_after_retry"] = bool(provider.get(h, v, t)[0])
                used += 1
            print(json.dumps(result), file=report)
    provider.db.close()


def assess(cuts, end):
    """Both edges need independent agreement, even when a sibling failed."""
    for i, cut in enumerate(cuts):
        if not cut:
            yield "failed_cut"
            continue
        a, b = cut
        left = a == 0 if i == 0 else cuts[i - 1] and cuts[i - 1][1] == a
        right = b == end if i == len(cuts) - 1 else cuts[i + 1] and cuts[i + 1][0] == b
        yield "review" if left and right and 0 <= a < b <= end else "hold_edge"


def replay_group(row, ref, items, db, marks):
    _, job, h = ref
    v = row["voice"]
    record = db.execute(
        """select u.text from jobs j join units u on u.id=j.unit
        where j.id=? and j.voice=? and j.sha=? and j.attempt<2 and j.state='accepted'""",
        (job, v, h),
    ).fetchone()
    if not record:
        return
    text = record[0]
    hit = marks.execute(
        "select marks,source from alignment where id=?",
        (p.mfa_provider.Provider.key(h, v, text),),
    ).fetchone()
    if not hit or not json.loads(hit[0]):
        return
    p.texts[ref], p.voices[ref] = text, v
    with p.provider.db:
        p.provider.db.execute(
            "insert or ignore into alignment values(?,?,?)",
            (p.provider.key(h, v, text), *hit),
        )
    lang = row["location"][2]
    end = len(p.timeline(ref, lang, text, p.MFA)[1])
    cuts, results = [], []
    for item, reason in items:
        trial = dict(
            item,
            timeline=p.MFA,
            alignment_key=p.catalog.key(json.loads(hit[0]), hit[1]),
        )
        trial.pop("processed_range", None)
        trial.pop("word_starts", None)
        result = dict(
            location=row["location"],
            voice=v,
            master=h,
            tokens=item["tokens"],
            original=reason,
        )
        try:
            clip = p.clip_for(row, trial, False)
            result["clip"] = clip
            cuts.append(clip["bounds"])
        except ValueError as exc:
            result["error"] = str(exc)
            cuts.append(None)
        results.append(result)
    for result, decision in zip(results, assess(cuts, end), strict=True):
        yield dict(result, decision=decision)


def shared(root, stores, dbs, limit):
    p.init_words(stores, root)
    p.provider = p.mfa_provider.Provider(root, stores)
    p.recipe, p.texts = "private-hold-replay", {}
    p.db = sqlite3.connect(":memory:")
    p.db.execute("create table clip(id text primary key,body text)")
    marks = readonly(LIVE / "mfa345.db")
    batch = json.loads((LIVE / "quality.json").read_bytes())["batch"]
    pages = {}
    with (
        gzip.open(p.HOME / "candidates.jsonl.gz") as f,
        (root / "shared.jsonl").open("x") as out,
    ):
        next(f)
        for row in map(json.loads, f):
            book, page, lang, par = row["location"]
            identity = (book, lang, row["voice"], page)
            if identity not in pages:
                path = LIVE / batch / (p.catalog.key(*identity) + ".json")
                pages[identity] = (
                    json.loads(path.read_bytes()) if path.exists() else None
                )
            manifest = pages[identity]
            if not manifest or manifest["page"] != list(identity):
                continue
            entries = manifest["rows"][par]
            start = len(row["words"])
            groups = defaultdict(list)
            for item, entry in zip(row["sentences"], entries[start:-1], strict=True):
                ref = p.candidate(item)
                if ref and "parent" in item:
                    groups[ref].append((item, entry.get("hold")))
            for ref, items in groups.items():
                if not any(why == "shared_group_hold" for _, why in items):
                    continue
                results = list(replay_group(row, ref, items, dbs[ref[0]], marks))
                if results:
                    for result in results:
                        print(json.dumps(result), file=out, flush=True)
                    limit -= 1
                    if not limit:
                        return


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["shared", "retry"])
    parser.add_argument("name")
    parser.add_argument("--limit", type=int, default=1)
    args = parser.parse_args()
    if not args.name.isidentifier() or args.limit < 1:
        parser.error("Use a fresh identifier and positive limit")
    os.umask(0o077)
    root = p.HOME / "hold-replay" / args.name
    root.mkdir(parents=True, exist_ok=False)
    dbs = {c: readonly(p.HOME / (c + ".db")) for c in ("original", "sentence-v1")}
    stores = {
        c: Path(db.execute("select value from meta where key='store'").fetchone()[0])
        for c, db in dbs.items()
    }
    if args.mode == "shared":
        shared(root, stores, dbs, args.limit)
    else:
        retry(root, stores, args.limit)
