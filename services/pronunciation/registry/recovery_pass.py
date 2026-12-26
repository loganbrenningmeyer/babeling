"""Private split-sentence recovery, never mutate an active selection."""

import bisect
import gzip
import json
import os
import shutil
import sqlite3
import sys

import catalog  # noqa: F401  # isort: skip
import itertools

import sentence_queue as q
from repair_first import require

import offline_alignment as off
import process_keyed as keyed
import process_selection as p
import quality
from integrate_campaign import FILE, ROOT, digest, dump, folder, lines, readonly, stores

out = folder / "keyed299"
cases = list(lines(folder / "recovery-triage.jsonl"))
ledger = {r["id"]: r for r in lines(folder.parent / "autonomous/trial/ledger.jsonl")}


def setup():
    os.umask(0o077)
    os.environ["B4_MFA_LOCAL_ONLY"] = "1"
    out.mkdir(exist_ok=True)
    p.init_words(stores(), out)
    p.mfa_provider.remote = keyed.remote
    p.provider = keyed.KeyedProvider(out, stores())
    p.MFA = off.FAMILY
    p.texts = {}
    p.recipe = keyed.VERSION
    p.db = sqlite3.connect(":memory:")
    p.db.execute("create table clip(id text primary key, body text)")
    todo = {}
    with q.readonly(ROOT) as db:
        for r in cases:
            require(len(r["spans"]) == len(r["receipts"]), "spans")
            for (_, _, unit), (j, state, n, h) in zip(r["spans"], r["receipts"]):
                v = r["voice"]
                u, vv, s, a, hh, t = db.execute(
                    "select j.unit,j.voice,j.state,j.attempt,j.sha,u.text from jobs j join units u on u.id=j.unit where j.id=?",
                    (j,),
                ).fetchone()
                require(
                    (u, vv, s, a, hh) == (unit, v, state, n, h) and s == "accepted",
                    "receipt",
                )
                ref = ("original", j, h)
                p.voices[ref] = v
                p.texts[ref] = t
                todo[ref] = (ref, v, t)
    print(len(todo), "masters", keyed.VERSION, flush=True)
    if sys.argv[1:] == ["align"]:
        if (keyed.ROOT / "mfa345.db").exists():
            db = readonly(keyed.ROOT / "mfa345.db")
            for ref, v, t in todo.values():
                hit = db.execute(
                    "select * from alignment where id=?",
                    (p.provider.key(ref[2], v, t),),
                ).fetchone()
                if hit and json.loads(hit[1]):
                    p.provider.db.execute(
                        "insert or ignore into alignment values(?,?,?)", hit
                    )
            db.close()
            p.provider.db.commit()
        print(
            "cached",
            p.provider.db.execute("select count(*) from alignment").fetchone(),
            flush=True,
        )
        p.provider.prepare(list(todo.values()))
    return list(todo.values())


def export():
    todo = setup()
    files = out / "masters"
    files.mkdir(exist_ok=True)
    info = []
    for (_, job, h), v, t in todo:
        path = stores()["original"] / h[:2] / h[2:4] / (h + ".flac")
        require(digest(path) == h, "hash")
        target = files / (h + ".flac")
        if not target.exists():
            shutil.copyfile(path, target)
        info.append({"h": h, "lang": v[:2]})
    dump(out / "blind.jsonl", info)
    wanted = {
        (
            '{"location":'
            + json.dumps(r["location"], separators=(",", ":"))
            + ',"voice":"'
            + r["voice"]
            + '"'
        ).encode()
        for r in cases
    }
    require(
        digest(FILE) == next(lines(folder / "current.jsonl"))[1],
        "batch",
    )
    with gzip.open(FILE, "rb") as f:
        selected = [json.loads(b) for b in f if b.split(b',"pane_sha"', 1)[0] in wanted]
    require(len(selected) == len(wanted), "missing panes")
    dump(out / "rows.jsonl", selected)


locs = {tuple(r["location"]) for r in cases}
paras = {
    tuple(z[:4]): z[4:]
    for z in lines(ROOT / "split-audit/verified.jsonl")
    if tuple(z[:4]) in locs
}


def surface(r, a, b):
    raw, ch, _, offs = paras[tuple(r["location"])]
    base = ch[0][2]
    return raw[offs[a - base] : offs[b - base]].strip()


def norm(t):
    return "".join(c for c in t.casefold() if c.isalnum())


def part(r, row, span, receipt):
    a, b, _u = span
    j, _, _attempt, h = receipt
    ref = ("original", j, h)
    t = p.texts[ref]
    l, z = r["tokens"]
    lo, hi = max(a, l), min(b, z)
    raw, ch, _, offsets = paras[tuple(r["location"])]
    base = ch[0][2]
    require(p.digest(raw.encode()) == row["source_sha"], "source drift")
    matches = list(p.align.pattern.finditer(t))
    words = []
    for m in p.align.pattern.finditer(raw, offsets[a - base], offsets[b - base]):
        i = bisect.bisect_right(offsets, m.start()) - 1 + base
        k = bisect.bisect_left(offsets, m.end()) + base
        words.append({"tokens": [i, k], "text": m.group()})
    require(
        [m.group() for m in matches] == [w["text"] for w in words], "word projection"
    )
    if surface(r, lo, hi) == ".":
        return {
            "job": j,
            "master": h,
            "tokens": [lo, hi],
            "text": ".",
            "punctuation": True,
            "cut": False,
        }
    edges = sorted(
        {a, b, lo, hi}
        | {
            n
            for s in row["sentences"]
            for n in s["tokens"]
            if a < n < b and not lo < n < hi
        }
    )
    items = []
    target = None
    for start, end in itertools.pairwise(edges):
        ix = [i for i, w in enumerate(words) if start <= w["tokens"][0] < end]
        if not ix:
            continue
        i, k = ix[0], ix[-1] + 1
        whole = i == 0 and k == len(words)
        text = t if whole else t[matches[i].start() : matches[k - 1].end()]
        if (start, end) == (lo, hi):
            target = len(items)
        items.append(
            dict(
                tokens=[start, end],
                text=text,
                state="process" if whole else "needs_isolation",
                **({"take": ref} if whole else {"parent": ref}),
            )
        )
    require(target is not None, "empty target")
    view = dict(row, words=words, sentences=items, paragraph={"state": "blocked"})
    item = items[target]
    failures = {}
    clips = off.aligned_items(view, failures)
    result = {
        "job": j,
        "master": h,
        "tokens": [lo, hi],
        "text": item["text"],
        "cut": item["state"] != "process",
        "siblings": len(items) - 1,
        "neighbors_verified": len(clips) - (target in clips),
        "failures": failures,
    }
    if target not in clips:
        return dict(result, hold=failures[target])
    clip = clips[target]
    status, why = quality.assess(item, {"clips": [clip]}, "sentence")
    if status != "verified":
        return dict(result, hold=why)
    wanted = [w["tokens"] for w in words if lo <= w["tokens"][0] < hi]
    original = [w["tokens"] for w in row["words"] if lo <= w["tokens"][0] < hi]
    grouped = (
        clip["coarse"]
        or clip["tokens"] != wanted
        or wanted != original
        or any(i[1] > k[0] for i, k in itertools.pairwise(wanted))
    )
    return dict(result, clip=clip, grouped=grouped)


def render():
    setup()
    quality.ROOT = out
    rows = {(*r["location"], r["voice"]): r for r in lines(out / "rows.jsonl")}
    dest = out / "results.jsonl"
    done = {x["id"] for x in lines(dest)} if dest.exists() else set()
    with dest.open("a") as f:
        for r in cases:
            if r["id"] in done:
                continue
            row = rows[(*r["location"], r["voice"])]
            if not all(
                p.provider.get(h, r["voice"], p.texts["original", j, h])
                for j, _, _, h in r["receipts"]
            ):
                continue
            parts = [
                part(r, row, s, t)
                for s, t in zip(r["spans"], r["receipts"], strict=True)
            ]
            require(
                norm(" ".join(x["text"] for x in parts))
                == norm(ledger[r["id"]]["old_text"])
                == norm(surface(r, *r["tokens"])),
                "target mismatch",
            )
            print(
                json.dumps(dict(r, parts=parts, version=keyed.VERSION)),
                file=f,
                flush=True,
            )
            done.add(r["id"])
            if len(done) % 25 == 0:
                print(len(done), flush=True)
    print("complete", len(done))


if __name__ == "__main__":
    {"export": export, "align": setup, "render": render}[sys.argv[1]]()
