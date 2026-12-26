"""Audio First offline mapping integration. Keep the registry, MFA cache and live queue read-only."""

import argparse
import gzip
import hashlib
import json
import os
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import catalog  # isort: skip
import itertools

import sentence_queue as q
from repair_first import prompt

import process_selection as renderer
import quality
from campaign_maps import combine
from campaign_packets import OUT, ROOT, encode, lines, signature, snapshot
from selection_store import FILE, HOME, query, validate

folder = OUT.parent / "integration"
trial = OUT / "trial"


def dump(path, records):
    path.write_text("".join(encode(r) + "\n" for r in records))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def prepare():
    assert snapshot(folder / "current.jsonl") == snapshot(OUT / "current.jsonl")
    for name, h in json.loads((OUT / "manifest.json").read_text())["sha256"].items():
        assert digest(OUT / name) == h, name
    with (folder / "current.jsonl").open() as f:
        tag, batch, _count = json.loads(next(f))
    assert tag == "batch" and digest(FILE) == batch
    cases = [r for r in lines(trial / "ledger.jsonl") if r["alternatives"]]
    assert len(cases) == 458
    scopes = {
        (*m["location"], r["voice"])
        for r in cases
        for d in r["alternatives"]
        for m in d["members"]
    }
    wanted = {
        (
            '{"location":'
            + json.dumps(k[:4], separators=(",", ":"))
            + ',"voice":"'
            + k[4]
            + '"'
        ).encode()
        for k in scopes
    }
    with gzip.open(FILE, "rb") as f:
        assert json.loads(next(f))["edition"] == q.RUN
        selected = [json.loads(b) for b in f if b.split(b',"pane_sha"', 1)[0] in wanted]
    assert len(selected) == len(scopes)
    dump(folder / "source.jsonl", selected)
    print("source rows", len(selected))


def cases():
    source = {(*x["location"], x["voice"]): x for x in lines(folder / "source.jsonl")}
    result = [r for r in lines(trial / "ledger.jsonl") if r["alternatives"]]
    for r in result:
        if r["index"] not in (267, 268, 269):
            continue
        m = r["alternatives"][0]["members"][-1]
        lo, end = m["tokens"]
        orig = source[(*m["location"], r["voice"])]["sentences"][0]
        assert (
            lo == 0
            and orig["tokens"][1] > end
            and orig["text"].startswith(m["text"])
            and orig["state"] == "process"
        )
        t = orig["text"][len(m["text"]) :].strip()
        tail = {
            "location": m["location"],
            "tokens": [end, orig["tokens"][1]],
            "text": t,
            "units": m["units"],
            "source_sha": m["source_sha"],
            "group_chars": [0, len(t)],
        }
        r["alternatives"].append(
            {
                "id": q.identity(m["location"][2], r["voice"], t),
                "text": t,
                "members": [tail],
                "action": "preserve_remainder",
                "reference": r["reference"],
            }
        )
    return result


def masters():
    keys = {
        (v, r["voice"])
        for r in cases()
        for d in r["alternatives"]
        for m in d["members"]
        for v in m["units"]
    }

    spans = defaultdict(list)
    for tag, *a in lines(folder / "current.jsonl"):
        if tag == "span":
            spans[tuple(a[:3])].append(a[3:6])
    for r in lines(folder / "source.jsonl"):
        a, b = r["paragraph"]["tokens"]
        keys.update(
            (u, r["voice"])
            for lo, hi, u in spans[tuple(r["location"][:3])]
            if lo < b and hi > a
        )
    orig = {}
    for tag, *args in lines(folder / "current.jsonl"):
        if tag != "take":
            continue
        c, j, v, _l, u, t, h, _o = args
        if c == "original" and (u, v) in keys:
            assert (u, v) not in orig
            orig[u, v] = (j, t, h)
    return orig


def stores():
    with closing(readonly(HOME / "original.db")) as db:
        return {
            "original": Path(
                db.execute("select value from meta where key='store'").fetchone()[0]
            )
        }


def align():
    root = folder / "private-mfa"
    root.mkdir(exist_ok=True)
    cache = renderer.mfa_provider.Provider(root, stores())
    orig = masters()
    todo = {}
    with closing(readonly(HOME / "mfa-only/mfa345.db")) as live:
        for r in cases():
            v = r["voice"]
            for d in r["alternatives"]:
                units = {u for m in d["members"] for u in m["units"]}
                if len(units) != 1:
                    continue
                j, t, h = orig[units.pop(), v]
                key = cache.key(h, v, t)
                hit = live.execute(
                    "select * from alignment where id=?", (key,)
                ).fetchone()
                if hit:
                    cache.db.execute(
                        "insert or ignore into alignment values (?,?,?)", hit
                    )
                todo[key] = (("original", j, h), v, t)
        cache.db.commit()
    print("total masters", len(todo), flush=True)
    os.environ["B4_MFA_LOCAL_ONLY"] = "1"
    cache.prepare(list(todo.values()))


def unique_units(d):
    return list(dict.fromkeys(u for m in d["members"] for u in m["units"]))


def mapped_words(row, m):
    lo, hi = m["tokens"]
    selected = []
    for w in row["words"]:
        a, b = w["tokens"]
        if a >= hi or b <= lo:
            continue
        assert lo <= a < b <= hi, ("crossing word", row["location"], a, b)
        if "silent_proposal" in m:
            i, j = m["silent_proposal"]
            if i <= a < b <= j:
                continue
            assert a >= j or b <= i
        selected.append(w)
    return selected


def cut_check(source, orig, entries):
    root = folder / "private-mfa"
    renderer.provider = renderer.mfa_provider.Provider(root, stores())
    renderer.init_words(stores(), root)
    quality.ROOT = root
    renderer.texts = {}
    renderer.recipe = signature(
        [
            digest(Path(f.__file__))
            for f in (renderer, renderer.build, renderer.level, renderer.mfa_provider)
        ]
    )
    renderer.db = sqlite3.connect(":memory:")
    renderer.db.execute("create table clip(id text primary key,body text)")
    results = {}
    for r, d in entries:
        units = unique_units(d)
        if len(units) != 1:
            continue
        v = r["voice"]
        assert len(d["members"]) == 1
        m = d["members"][0]
        sr = source[(*m["location"], v)]
        job, t, h = orig[units[0], v]
        ref = ("original", job, h)
        renderer.voices[ref] = v
        renderer.texts[ref] = t
        item = {
            "tokens": m["tokens"],
            "text": m["text"],
            "timeline": renderer.MFA,
            "state": "needs_isolation",
            "parent": ref,
        }
        rec = renderer.provider.get(h, v, t)
        result = {
            "ref": ref,
            "tokens": m["tokens"],
            "id": d["id"],
            "case": r["id"],
            "index": r["index"],
            "voice": v,
            "location": m["location"],
        }
        try:
            if not rec or not rec[0]:
                raise ValueError(
                    "missing_mfa" if not rec else rec[1].rsplit(":", 1)[-1]
                )
            item["alignment_key"] = catalog.key(*rec)
            clip = renderer.clip_for(sr, item, False)
            status, why = quality.assess(item, {"clips": [clip]}, "sentence")
            if status != "verified":
                raise ValueError(why)
            result.update(clip=clip, status="verified", reason=why)
        except ValueError as exc:
            result.update(status="hold", reason=str(exc))
        assert d["id"] not in results
        results[d["id"]] = result
    grouped = defaultdict(list)
    for x in results.values():
        grouped[x["ref"]].append(x)
    for grp in grouped.values():
        grp.sort(key=lambda z: z["tokens"])
        for a, b in itertools.pairwise(grp):
            if a["status"] == b["status"] == "verified":
                end = a["clip"]["bounds"][1]
                start = b["clip"]["bounds"][0]
                if end > start or (a["tokens"][1] == b["tokens"][0] and end != start):
                    for item in [a, b]:
                        item.update(status="hold", reason="mfa_neighbor")
    dump(folder / "cuts.jsonl", results.values())
    print("cuts", Counter(v["reason"] for v in results.values()), flush=True)
    return results


def data():
    src = {(*r["location"], r["voice"]): r for r in lines(folder / "source.jsonl")}
    return src, masters()


def dependent(source):
    info = {
        x["id"]: x
        for x in lines(trial / "ledger.jsonl")
        if x["reason"] == "blocked_dependency"
    }
    inventory = {
        x["id"]: x
        for x in lines(ROOT / "phase-a5-2/inventory.jsonl")
        if x["id"] in info
    }
    for k, r in info.items():
        doc = inventory[k]
        assert doc["text"] == r["old_text"] and doc["reference"] == r["reference"]
        (o,) = doc["occurrences"]
        assert (
            o["location"] == r["location"]
            and o["tokens"] == r["tokens"]
            and o["source_sha"] == r["source_sha"]
        )
        assert source[(*o["location"], r["voice"])]["source_sha"] == o["source_sha"]
        m = dict(o, text=doc["text"], group_chars=[0, len(doc["text"])])
        r["alternatives"] = [
            {
                "action": "dependent",
                "members": [m],
                "text": m["text"],
                "id": k,
                "reference": r["reference"],
            }
        ]
        yield r


def claims(members):
    bounds = defaultdict(list)
    for m in members:
        bounds[tuple(m["location"])].append(m["tokens"])
    for parts in bounds.values():
        assert all(a[1] == b[0] for a, b in itertools.pairwise(parts))
    return {k: [v[0][0], v[-1][1]] for k, v in bounds.items()}


def check_member(m, sr, paras):
    loc = tuple(m["location"])
    raw, ch, _, offs = paras[loc]
    start = ch[0][2]
    a, b = m["tokens"]
    assert start <= a < b <= ch[-1][3]
    c, d = offs[a - start], offs[b - start]
    assert m.get("chars", [c, d]) == [c, d]
    assert sr["source_sha"] == m["source_sha"] == q.digest(raw.encode())
    assert m["units"] == [u for _, u, s, e in ch if s < b and e > a and u]
    before = prompt(raw[c:d], loc[2])
    assert before == m.get("printed", m["text"])
    if "silent_proposal" in m:
        lo, hi = m["silent_proposal"]
        assert a <= lo < hi <= b
        l, h = offs[lo - start], offs[hi - start]
        assert raw[l:h].strip() in ("[16]", "”", "„", "“")
        assert prompt(raw[c:l] + raw[h:d], loc[2]).replace(" ,", ",") == m[
            "text"
        ].replace(" ,", ",")
    elif "word_proposal" not in m:
        assert m["text"] == before
    words = mapped_words(sr, m)
    tokens = [w["tokens"] for w in words]
    assert all(i[1] <= j[0] for i, j in itertools.pairwise(tokens))
    spoken = renderer.align.pattern.findall(m["text"])
    expanded = []
    for w in words:
        if w.get("text"):
            expanded.append(w["text"])
            continue
        i, j = w["tokens"]
        if w["state"] != "ambiguous" or j != i + 1:
            return False
        pair = renderer.align.pattern.findall(raw[offs[i - start] : offs[j - start]])
        if len(pair) != 2 or sorted(w["requests"]) != sorted(
            [[i, j, "exact", x] for x in pair]
        ):
            return False
        m.setdefault("shared_highlights", []).append(
            {"tokens": [i, j], "words": pair, "offset": len(expanded)}
        )
        expanded.extend(pair)
    return expanded == spoken


def components(entries):
    parent = {r["id"]: r["id"] for r in entries}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    owners = {}
    for r in entries:
        links = {
            ("unit", r["voice"], u) for d in r["alternatives"] for u in unique_units(d)
        }
        if r["block"]:
            links.add(("block", r["block"]))
        for link in links:
            parent[find(r["id"])] = find(owners.setdefault(link, r["id"]))
    return {k: find(k) for k in parent}


def original_receipts(orig):
    receipts = {}

    with closing(q.readonly(ROOT)) as db:
        for (u, v), (j, t, h) in orig.items():
            row = db.execute(
                "select j.unit,j.voice,j.state,j.attempt,j.sha,u.text from jobs j join units u on u.id=j.unit where j.id=?",
                (j,),
            ).fetchone()
            assert row and row[:3] == (u, v, "accepted") and row[4:] == (h, t)
            receipts[u, v] = [j, "accepted", row[3], h]
    return receipts


def project(row, edits):
    out = []
    removed = []
    edits = sorted(edits, key=lambda s: s["tokens"])
    src = row["sentences"]
    i = j = 0
    while i < len(src):
        if j == len(edits) or src[i]["tokens"][1] <= edits[j]["tokens"][0]:
            out.append(src[i])
            i += 1
            continue
        assert src[i]["tokens"][0] == edits[j]["tokens"][0], (
            "uncovered prefix",
            row["location"],
        )
        end = src[i]["tokens"][1]
        removed.append(src[i])
        i += 1
        while True:
            assert j < len(edits)
            item = edits[j]
            assert item["tokens"][0] < item["tokens"][1]
            out.append(item)
            j += 1
            while end < item["tokens"][1]:
                assert i < len(src) and end == src[i]["tokens"][0]
                end = src[i]["tokens"][1]
                removed.append(src[i])
                i += 1
            if end == item["tokens"][1]:
                break
    assert j == len(edits)
    assert all(a["tokens"][1] == b["tokens"][0] for a, b in itertools.pairwise(out))
    assert all((x.get("take") or [None])[0] != "sentence-v1" for x in removed)
    return dict(
        row,
        sentences=out,
        paragraph={"tokens": row["paragraph"]["tokens"], "state": "blocked"},
    ), removed


def freeze(out, additions):
    plan = out / "plan"
    plan.mkdir(exist_ok=True)
    baseline = (trial / "combined.jsonl").read_bytes()
    data = plan / "regeneration.jsonl"
    data.write_bytes(
        baseline + b"".join((encode(r) + "\n").encode() for r in additions)
    )
    ids = plan / "ids.txt"
    ids.write_text("".join(x["id"] + "\n" for x in lines(data)))
    hashes = {p.name: digest(p) for p in [data, ids]}
    (plan / "manifest.json").write_text(
        encode(
            {
                "run": q.RUN,
                "hashes": hashes,
                "launchable": False,
                "publish": False,
                "baseline": q.digest(baseline),
            }
        )
    )
    selected, held = q.selection(plan, ids)
    assert not held and len(selected) == 7696 + len(additions)
    with (
        closing(q.readonly(q.FOLDER)) as live,
        closing(sqlite3.connect(":memory:")) as db,
    ):
        live.backup(db)
        q.check(db)
        q.idle(db)
        assert not db.execute("select 1 from leases").fetchone()

        def accepted():
            return db.execute(
                "select j.*,s.record,t.* from jobs j join sentences s on j.id=s.job join takes t on j.id=t.job where state='accepted' order by j.id"
            ).fetchall()

        prior = accepted()
        assert len(prior) == 7723
        pending = {
            k for (k,) in db.execute("select candidate from sentences where selected=1")
        }
        assert pending == {
            x["id"] for x in lines(OUT.parent / "combined/combined.jsonl")
        }
        assert pending <= selected.keys()
        with db:
            q.stage(db, selected)
        assert db.execute("pragma integrity_check").fetchone() == ("ok",)
        assert accepted() == prior
        assert {
            k
            for (k,) in db.execute(
                "select candidate from sentences join jobs on job=id where state='pending'"
            )
        } == selected.keys()
        return {
            "hashes": hashes,
            "accepted": len(prior),
            "live": len(pending),
            "jobs": len(selected),
            "selection": db.execute(
                "select value from meta where key='selection'"
            ).fetchone()[0],
        }


def build():
    prepare()
    src, orig = data()
    a = cases()
    assert len(a) == 458
    entries = a + list(dependent(src))
    groups = components(entries)
    bad = defaultdict(set)
    used = {
        tuple(m["location"])
        for r in entries
        for d in r["alternatives"]
        for m in d["members"]
    }
    paras = {
        tuple(r[:4]): r[4:]
        for r in lines(ROOT / "split-audit/verified.jsonl")
        if tuple(r[:4]) in used
    }
    receipts = original_receipts(orig)
    store = stores()["original"]
    speeds = q.pace()
    with closing(q.readonly(ROOT)) as db:
        rates = {
            v: s / c
            for v, s, c in db.execute(
                "select voice,sum(seconds),sum(length(text)) from jobs j join units u on j.unit=u.id where j.kind='passage' and state='accepted' and length(text)>=100 group by voice"
            )
        }
    jobs = {}
    checked = set()
    for r in entries:
        v = r["voice"]
        g = groups[r["id"]]
        intervals = sorted(
            m["tokens"]
            for d in r["alternatives"]
            for m in d["members"]
            if m["location"] == r["location"]
        )
        assert intervals[0][0] <= r["tokens"][0] and intervals[-1][1] >= r["tokens"][1]
        assert all(x[1] == y[0] for x, y in itertools.pairwise(intervals))
        reason = bad[g]
        for d in r["alternatives"]:
            ms = d["members"]
            assert combine(ms) == {"text": d["text"], "members": ms}
            for m in ms:
                if not check_member(m, src[(*m["location"], v)], paras):
                    reason.add("word_alignment")
                if "word_proposal" in m:
                    reason.add("source_spelling")
            units = unique_units(d)
            takes = [receipts[u, v] for u in units]
            for j, _, attempt, h in takes:
                if attempt >= 2:
                    reason.add("retry")
                if h not in checked:
                    assert digest(store / h[:2] / h[2:4] / (h + ".flac")) == h
                    checked.add(h)
            first = ms[0]
            loc = first["location"]
            lang = loc[2]
            t = d["text"]
            assert (
                q.identity(lang, v, t) == d["id"] and d["reference"] == r["reference"]
            )
            spans = claims(ms)
            if len(units) == 1:
                continue
            o = {
                "scope": "mapping_group" if len(spans) > 1 else "mapping_repair",
                "atomic_tokens": None,
                "original_block": r["block"],
                "location": loc,
                "tokens": spans[tuple(loc)],
                "source_sha": first["source_sha"],
                "units": units,
                "receipts": takes,
                "block": g,
                "members": ms,
                "anchor_only": len(spans) > 1,
            }
            job = {
                "id": d["id"],
                "lang": lang,
                "voice": v,
                "text": t,
                "reference": r["reference"],
                "characters": len(t),
                "estimated_seconds": round(
                    max(len(t) * max(rates[v], speeds[v]), d.get("estimate_s") or 0), 4
                ),
                "lane": "shared_block",
                "flags": ["shared_block"],
                "allow_split": False,
                "retry": "whole_only",
                "status": "offline_only",
                "occurrences": [o],
            }
            q.validate(job)
            why = q.hold(job, speeds, True) or d.get("policy_hold")
            if why:
                reason.add(why)
            assert d["id"] not in jobs
            jobs[d["id"]] = job
    print(
        "checked",
        len(checked),
        Counter(tuple(sorted(bad[groups[r["id"]]])) for r in entries),
        flush=True,
    )
    cuts = {x["id"]: x for x in lines(folder / "cuts.jsonl")}
    quality.ROOT = folder / "private-mfa"
    out = folder / "integrated"
    out.mkdir(exist_ok=True)
    assert len(cuts) == 442
    changes = defaultdict(list)
    additions = []
    ledger = []
    blocked = defaultdict(set)
    refs = set(
        map(
            tuple,
            query(
                f"select json_build_array(campaign,s.source_job,encode(s.master_sha,'hex'),voice) from audio_source s join audio_take using(lookup_sha,master_sha) where encode(edition_sha,'hex')='{q.RUN}'"
            ),
        )
    )
    for r in entries:
        v = r["voice"]
        g = groups[r["id"]]
        row = {
            "index": r["index"],
            "id": r["id"],
            "voice": v,
            "block": g,
            "kind": "repair" if r in a else "dependency",
            "hold": sorted(bad[g]),
            "jobs": [],
            "cuts": [],
        }
        ledger.append(row)
        if bad[g]:
            continue
        for d in r["alternatives"]:
            k = d["id"]
            item = {"candidate": k, "block": g, "state": "needs_whole_take"}
            if k in jobs:
                additions.append(jobs[k])
                row["jobs"].append(k)
            else:
                cut = cuts[k]
                (m,) = d["members"]
                j, _, h = orig[unique_units(d)[0], v]
                assert (
                    cut["ref"] == ["original", j, h]
                    and cut["tokens"] == m["tokens"]
                    and cut["case"] == r["id"]
                    and cut["location"] == m["location"]
                )
                row["cuts"].append(k)
                item.update(
                    parent=cut["ref"], timeline=renderer.MFA, state="needs_isolation"
                )
                if cut["status"] == "verified":
                    clip = cut["clip"]
                    assert quality.media(clip) is None and clip["master"] == h
                    assert all(
                        m["tokens"][0] <= i < b <= m["tokens"][1]
                        for i, b in clip["tokens"]
                    )
                    item.update(
                        state="process_cut",
                        processed_range=clip["bounds"],
                        private_clip=clip["sha"],
                    )
                else:
                    blocked[g].add(cut["reason"])
            for m in d["members"]:
                changes[(*m["location"], v)].append(
                    dict(
                        item,
                        tokens=m["tokens"],
                        text=m["text"],
                        group_chars=m["group_chars"],
                    )
                )
    overlays = []
    for key, edits in changes.items():
        sr = src[key]
        new, _ = project(sr, edits)
        validate(
            new,
            (sr["pane_sha"], sr["build"], sr["source_sha"], *sr["paragraph"]["tokens"]),
            refs,
        )
        overlays.append(new)
    for x in ledger:
        x["pending_audio_checks"] = sorted(blocked[x["block"]])
    summary = freeze(out, additions)
    dump(out / "overlay.jsonl", overlays)
    dump(out / "rollback.jsonl", [src[k] for k in changes])
    dump(out / "dispositions.jsonl", ledger)
    dump(out / "cuts.jsonl", [cuts[k] for x in ledger for k in x["cuts"]])
    summary.update(
        rows=len(changes),
        masters=len(checked),
        cases=Counter(
            x["kind"]
            + (
                "_held"
                if x["hold"]
                else "_conditional"
                if x["pending_audio_checks"]
                else "_mapped"
            )
            for x in ledger
        ),
        cuts=Counter(cuts[k]["reason"] for x in ledger for k in x["cuts"]),
        publish=False,
        files={p.name: digest(p) for p in out.glob("*.jsonl")},
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary["cases"], summary["cuts"], summary["jobs"], summary["rows"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Validation requires assertions")
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for cmd in ("prepare", "align", "cuts", "build"):
        mode.add_argument("--" + cmd, action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare()
    elif args.align:
        align()
    elif args.cuts:
        cut_check(*data(), [(r, d) for r in cases() for d in r["alternatives"]])
    else:
        build()
