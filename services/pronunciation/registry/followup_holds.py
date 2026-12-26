"""Private follow-up over finished B.4 pages: apply the minimal-hold policy to held clips.

Reads the live audit, manifests and alignment caches. Writes only to
consolidated/followup/<name>/. Nothing is applied to live results.

Run in the process-selected environment:
    python followup_holds.py <name> --per-language 30    # random sample
    python followup_holds.py <name> --all                # every held paragraph

A full run resumes: run the same command again and saved paragraphs are skipped.
"""

import argparse
import fcntl
import json
import os
import random
import shutil
import sqlite3
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import italian_render as ir
import minimal_holds
from italian_render import LIVE, p, readonly

ITALIAN = p.HOME / "hold-replay" / "italian_keys_full"
HELD = ("failed", "uncertain")
HELD_SQL = "q.policy='mfa-only-dual-v2' and q.counts::text ~ '(sentence|paragraph)[.](failed|uncertain)[.]'"
MAX_ERRORS = 200


class CachedProvider(p.mfa_provider.Provider):
    """Read-only MFA timings. Recording-keyed Italian repairs come first."""

    def __init__(self):
        self.dbs = [readonly(ITALIAN / "mfa345.db"), readonly(LIVE / "mfa345.db")]
        probe = json.loads((ITALIAN / "phone-check.json").read_bytes())
        self.silent = {h for h, r in probe.items() if not r["phones"]}

    def get(self, h, v, t):
        if h in self.silent:
            return None
        for db in self.dbs:
            row = db.execute(
                "select marks,source from alignment where id=?", (self.key(h, v, t),)
            ).fetchone()
            if row and json.loads(row[0]):
                return json.loads(row[0]), row[1]
        return None


def init(out):
    ir.init(out)
    p.provider = CachedProvider()


def plan(row, old):
    """Held items with a recording, and every item sharing those recordings."""
    items = [*row["sentences"], row["paragraph"]]
    before = old["sentence"] + old["paragraph"]
    held = [i for i, d in enumerate(before) if d[2] in HELD]
    refs = {p.candidate(items[i]) for i in held} - {None}
    groups = {r: [i for i, x in enumerate(items) if p.candidate(x) == r] for r in refs}
    return items, before, held, groups


def merge(row, original, clips, skip):
    """Put new clips into a copy of the page results and rebuild sequences."""
    n = len(row["words"])
    items = [*row["sentences"], row["paragraph"]]
    results = list(original)
    for i, clip in clips.items():
        if i not in skip:
            results[n + i] = {"clips": [clip]}
    for i, item in enumerate(items):
        if "sequence" in item and item["state"] == "process":
            parts = [results[n + j] for j in item["sequence"]]
            if all(q.get("clips") for q in parts):
                results[n + i] = {"clips": [q["clips"][0] for q in parts]}
    return results


def damaged(before, after, original, clips, n, skip):
    """Previously verified items that the new clips would lose or move."""
    bad = set()
    for i, (prev, new) in enumerate(zip(before, after, strict=True)):
        if prev[2] != "verified":
            continue
        moved = (
            i in clips
            and i not in skip
            and clips[i]["bounds"] != original[n + i]["clips"][0]["bounds"]
        )
        if new[2] != "verified" or moved:
            bad.add(i)
    return bad


def process(data):
    batch, page, manifest, row, old, position, out = data
    par = row["location"][3]
    key = dict(batch=batch, page=page, par=par, position=position, manifest=manifest)
    raw = (LIVE / batch / (p.catalog.key(*page) + ".json")).read_bytes()
    if p.digest(raw) != manifest:
        return dict(key, skipped="manifest_changed")
    original = json.loads(raw)["rows"][position]
    items, before, held, groups = plan(row, old)
    n = len(row["words"])
    for ref, members in list(groups.items()):
        c, j, h = ref
        hit = receipts[c].execute(
            """select u.text from jobs j join units u on j.unit=u.id
               where j.id=? and j.sha=? and j.voice=? and j.attempt<2 and j.state='accepted'""",
            (j, h, page[2]),
        ).fetchone()
        if not hit:
            del groups[ref]
            continue
        p.texts[ref], p.voices[ref] = hit[0], page[2]
    targets = {i for m in groups.values() for i in m}
    subset = [x if i in targets else {"state": "blocked"} for i, x in enumerate(items)]
    failures = {}
    clips = minimal_holds.aligned_items(
        dict(row, sentences=subset[:-1], paragraph=subset[-1]), failures
    )
    skip, protected = set(), 0
    while True:
        results = merge(row, original, clips, skip)
        fresh = {c["sha"] for i, c in clips.items() if i not in skip}
        current = ir.classify(row, results, fresh, p.OUT)
        after = current["sentence"] + current["paragraph"]
        bad = damaged(before, after, original, clips, n, skip)
        if not bad:
            break
        # Undo whole recordings. If none can be blamed, undo the paragraph.
        undo = {i for m in groups.values() if bad & set(m) for i in m} - skip
        undo = undo or (set(clips) - skip)
        p.require(undo, "could not restore verified clips")
        skip |= undo
        protected += 1
    changes = []
    for i in held:
        new = after[i]
        changes.append(
            dict(
                index=n + i,
                mode="paragraph" if i == len(items) - 1 else "sentence",
                previous=before[i][3],
                recovered=new[2] == "verified",
                reason=new[3] if new[2] == "verified" else failures.get(i, new[3]),
                # A sequence paragraph plays several clips. Keep all of them.
                clips=results[n + i]["clips"] if new[2] == "verified" else [],
            )
        )
    kept = [i for i, d in enumerate(before) if d[2] == "verified"]
    return dict(
        key,
        changes=changes,
        protected=protected,
        verified_before=len(kept),
        audio_replaced=sum(
            [c["sha"] for c in results[n + i]["clips"]]
            != [c["sha"] for c in original[n + i]["clips"]]
            for i in kept
        ),
    )


def select(per_language, seed):
    """A repeatable random sample of audited paragraphs with held clips."""
    rows = []
    for lang in ("de", "en", "es", "fr", "it"):
        keys = list(
            p.query(f"""select json_build_array(batch,book,lang,voice,page,par) from audio_quality
              where lang='{lang}' and policy='mfa-only-dual-v2'
              and counts::text ~ '(sentence|paragraph)[.](failed|uncertain)[.]'
              order by md5(concat(book,voice,page,par,'{int(seed)}')) limit {int(per_language)}""")
        )
        for batch, book, lg, voice, page, par in keys:
            where = f"q.batch='{batch}' and q.book='{book}' and q.lang='{lg}' and q.voice='{voice}' and q.page={int(page)}"
            rows += p.query(f"""select json_build_array(q.batch,json_build_array(q.book,q.lang,q.voice,q.page),
              q.manifest,s.mapping,q.decisions,
              (select count(*) from audio_selection a where a.batch=q.batch and a.book=q.book
               and a.lang=q.lang and a.voice=q.voice and a.page=q.page and a.par<q.par))
              from audio_quality q join audio_current_selection s using(batch,book,lang,voice,page,par)
              where {where} and q.par={int(par)} and q.policy='mfa-only-dual-v2'""")
    return rows


def groups():
    """(lang, book, voice, held paragraphs), one batch of rows each."""
    return list(
        p.query(f"""select json_build_array(q.lang,q.book,q.voice,count(*)) from audio_quality q
          join audio_current_selection s using(batch,book,lang,voice,page,par)
          where {HELD_SQL} group by q.lang,q.book,q.voice order by q.lang,q.book,q.voice""")
    )


def group_rows(lang, book, voice):
    """Every held paragraph of one book and voice, in one request."""
    p.require(all(v.replace("-", "").replace("_", "").isalnum() for v in (lang, book, voice)), "Invalid key")
    return list(
        p.query(f"""with position as (
            select batch,page,par,row_number() over (partition by batch,page order by par)-1 as n
            from audio_selection where lang='{lang}' and book='{book}' and voice='{voice}')
          select json_build_array(q.batch,json_build_array(q.book,q.lang,q.voice,q.page),
            q.manifest,s.mapping,q.decisions,position.n)
          from audio_quality q join audio_current_selection s using(batch,book,lang,voice,page,par)
          join position on position.batch=q.batch and position.page=q.page and position.par=q.par
          where {HELD_SQL} and q.lang='{lang}' and q.book='{book}' and q.voice='{voice}'
          order by q.page,q.par""")
    )


def identity(page, par):
    return (*page, par)


def saved(path):
    """Finished records from an earlier attempt. Errors and a torn last line are redone."""
    records = []
    if path.exists():
        for line in path.open():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "error" not in record:
                records.append(record)
    return records


def attempt(data):
    """One bad paragraph must not end a long run."""
    try:
        return process(data)
    except Exception as exc:
        batch, page, manifest, row, _, position, _ = data
        return dict(batch=batch, page=page, par=row["location"][3], position=position,
                    manifest=manifest, error=f"{type(exc).__name__}: {exc}")


def run_all(out, workers):
    todo = groups()
    total = sum(g[3] for g in todo)
    path = out / "patches.jsonl"
    records = saved(path)
    done = {identity(r["page"], r["par"]) for r in records}
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r) + "\n" for r in records))
    tmp.replace(path)
    start_time, resumed, errors = time.time(), len(done), 0

    def progress(state):
        t = out / "progress.tmp"
        t.write_text(json.dumps(dict(
            state=state, total=total, done=len(records), errors=errors, resumed=resumed,
            started=start_time, updated=time.time(), pid=os.getpid(),
            recovered=sum(c["recovered"] for r in records for c in r.get("changes", [])),
        )))
        t.replace(out / "progress.json")

    print(total, "held paragraphs,", resumed, "already saved", flush=True)
    progress("running")
    with ProcessPoolExecutor(workers, initializer=start, initargs=(out,)) as pool, path.open("a") as f:
        for lang, book, voice, _ in todo:
            p.require(shutil.disk_usage(p.HOME).free > 12 * 1024**3, "Disk reserve")
            rows = [(*r, out) for r in group_rows(lang, book, voice) if identity(r[1], r[3]["location"][3]) not in done]
            for i, record in enumerate(pool.map(attempt, rows, chunksize=2), 1):
                print(json.dumps(record), file=f, flush=True)
                if "error" in record:
                    errors += 1
                    print("error", record["page"], record["par"], record["error"], flush=True)
                    p.require(errors <= MAX_ERRORS, "Too many errors")
                else:
                    records.append(record)
                if i % 25 == 0:
                    progress("running")
            progress("running")
            print(lang, book, voice, len(rows), "done", len(records), "of", total, flush=True)
    report = dict(summarize(records), total_paragraphs=total, errors=errors)
    (out / "report.json").write_text(json.dumps(report, indent=2))
    progress("complete" if not errors else "complete with errors")
    print(json.dumps(report, indent=2))


def summarize(records):
    changes = [(r["page"][1], c) for r in records for c in r.get("changes", [])]
    by = lambda f: dict(Counter(f(lang, c) for lang, c in changes).most_common())
    direct = [c["clips"][0] for _, c in changes if len(c["clips"]) == 1]
    return dict(
        paragraphs=len(records),
        skipped=sum("skipped" in r for r in records),
        held=len(changes),
        recovered=sum(c["recovered"] for _, c in changes),
        held_by_language=by(lambda g, c: g),
        recovered_by_language=dict(Counter(g for g, c in changes if c["recovered"])),
        held_before=by(lambda g, c: c["previous"]),
        recovered_from=dict(Counter(c["previous"] for _, c in changes if c["recovered"]).most_common()),
        still_held=dict(Counter(c["reason"] for _, c in changes if not c["recovered"]).most_common()),
        # Sequence paragraphs reuse sentence clips, so only direct cuts count here.
        aligner=dict(Counter(x.get("aligner", "sequence") for x in direct)),
        single_cue=sum(bool(x.get("coarse")) for x in direct),
        estimated_edges=sum(
            any(e.get("method") == "aligned_midpoint" for e in x.get("checked_edges") or [])
            for x in direct
        ),
        sequences=sum(len(c["clips"]) > 1 for _, c in changes),
        paragraphs_protected=sum(bool(r.get("protected")) for r in records),
        verified_before=sum(r.get("verified_before", 0) for r in records),
        verified_audio_replaced=sum(r.get("audio_replaced", 0) for r in records),
    )


def start(out):
    global receipts
    init(out)
    receipts = {c: readonly(p.HOME / (c + ".db")) for c in ("original", "sentence-v1")}


def main():
    args = argparse.ArgumentParser()
    args.add_argument("name")
    args.add_argument("--per-language", type=int, default=30)
    args.add_argument("--seed", type=int, default=1)
    args.add_argument("--all", action="store_true")
    args.add_argument("--workers", type=int, default=3)
    args = args.parse_args()
    os.umask(0o077)
    out = p.HOME / "followup" / args.name
    p.require(shutil.disk_usage(p.HOME).free > 12 * 1024**3, "Disk reserve")
    if args.all:
        out.mkdir(parents=True, exist_ok=True)
        lock = (out / "run.lock").open("w")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return run_all(out, args.workers)
    out.mkdir(parents=True, exist_ok=False)
    rows = [(*r, out) for r in select(args.per_language, args.seed)]
    print(len(rows), "paragraphs", flush=True)
    records = []
    with ProcessPoolExecutor(3, initializer=start, initargs=(out,)) as pool, (out / "patches.jsonl").open("w") as f:
        for i, record in enumerate(pool.map(process, rows), 1):
            records.append(record)
            print(json.dumps(record), file=f, flush=True)
            if i % 25 == 0:
                print(i, "of", len(rows), flush=True)
    report = summarize(records)
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
