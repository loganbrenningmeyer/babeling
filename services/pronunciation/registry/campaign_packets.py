"""Private Audio First evidence packets. Run with the existing registry Python environment."""

import csv
import gzip
import hashlib
import json
import os
from collections import Counter, defaultdict
from functools import lru_cache

import catalog  # isort: skip
import sentence_queue as q
from repair_first import prompt

from corrections import pane_digest, project, verified

ROOT = catalog.default
AUDIT = ROOT.parents[1] / "work/split-reconciliation"
BASE = AUDIT / "context"
OUT = AUDIT / "autonomous"


def rows(path):
    with path.open() as f:
        yield from csv.DictReader(f)


def lines(path):
    with path.open() as f:
        yield from map(json.loads, f)


def encode(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def signature(x):
    return q.digest(encode(x).encode())


def snapshot(path):
    with path.open("rb") as f:
        return Counter(hashlib.sha256(s).digest() for s in f)


def location(x):
    return x["book"], int(x["page"]), x["language"], int(x["paragraph"])


def surface(p, i, j):
    return "".join(
        a + b for a, b in zip(p["words"][i:j], p["spaces"][i:j], strict=True)
    )


def extract():
    assert snapshot(OUT / "current.jsonl") == snapshot(AUDIT / "snapshot.jsonl")
    releases = json.loads((ROOT / "published.json").read_text())

    @lru_cache(maxsize=8)
    def page(book, n):
        m = json.loads(verified(releases[book]["pin"]))["pages"][str(n)]
        return json.loads(gzip.decompress(verified(m)))["alignments"], m["sha256"]

    def edition(loc, i, j, raw, base, end):
        book, n, lang, _par = loc
        release = releases[book]
        orig = release["lang"]
        pairs, pin = page(book, n)
        k, pair = next(
            (k, p) for k, p in pairs.items() if p and {lang, orig} <= set(k.split("-"))
        )
        side = "src" if k.startswith(lang) else "tgt"
        source = "src" if k.startswith(orig) else "tgt"
        if str(n) in release["edits"]:
            check, edits = release["edits"][str(n)]
            assert pane_digest(pair[source]) == check
            pair = project(pair, source, edits)
        assert surface(pair[side], base, end) == raw
        if lang == orig:
            idx = list(range(i, j))
        else:
            links = pair["align"][side + "To" + source.title()]
            idx = sorted({y for t in range(i, j) for y in links.get(str(t), [])})
        assert idx and 0 <= min(idx) <= max(idx) < len(pair[source]["words"])
        pane = pair[source]
        first, last = pane["sentIds"][idx[0]], pane["sentIds"][idx[-1]]
        lo = min(idx[0], *pane["sentToWordIds"].get(str(first), [idx[0]]))
        hi = max(idx[-1], *pane["sentToWordIds"].get(str(last), [idx[-1]])) + 1
        return {
            "edition": pin,
            "source_lang": orig,
            "source": surface(pane, lo, hi),
            "source_tokens": [lo, hi],
            "aligned": idx,
        }

    cases = list(rows(BASE / "review.csv"))
    targets = {k: r for r in cases for k in r["ids"].split()}
    occ = [x for x in rows(BASE / "occurrences.csv") if x["id"] in targets]
    contexts = {
        (x["id"], location(x), x["start"], x["end"]): x
        for x in rows(BASE / "context.csv")
    }
    assert len(targets) == 1143
    paras = {tuple(r[:4]): r[4:] for r in lines(ROOT / "split-audit/verified.jsonl")}
    pages = defaultdict(list)
    for loc in sorted(paras):
        pages[loc[0], loc[2]].append(loc)
    groups = defaultdict(list)
    for x in occ:
        groups[location(x), int(x["start"]), int(x["end"]), x["text"]].append(x)
    out = []
    for (loc, i, j, t), items in sorted(groups.items()):
        book, n, l, _par = loc
        raw, ch, _, ofs = paras[loc]
        base = ch[0][2]
        a, b = ofs[i - base], ofs[j - base]
        left, right = raw[:a].strip(), raw[b:].strip()
        seq = pages[book, l]
        pos = seq.index(loc)
        if not left and pos and seq[pos - 1][1] >= n - 1:
            left = paras[seq[pos - 1]][0].strip()
        if not right and pos + 1 < len(seq) and seq[pos + 1][1] <= n + 1:
            right = paras[seq[pos + 1]][0].strip()
        printed = prompt(raw[a:b], l)
        routes = set()
        why = set()
        voices = []
        for x in items:
            k = x["id"]
            assert q.identity(l, x["voice"], t) == k
            u = contexts.get((k, loc, str(i), str(j)))
            if u:
                assert (
                    u["original"] == printed
                    and u["spoken"] == t
                    and u["source_sha"] == q.digest(raw.encode())
                )
            routes.add(x["route"])
            why.add(targets[k]["reasons"])
            voices.append(
                {
                    "id": k,
                    "voice": x["voice"],
                    "jobs": x["source_jobs"],
                    "units": x["units"],
                    "block": x["block"],
                    "route": x["route"],
                }
            )
        doc = dict(
            loc=loc,
            tokens=[i, j],
            chars=[a, b],
            source_sha=q.digest(raw.encode()),
            text=t,
            printed=printed,
            left=left[-240:],
            right=right[:240],
            voices=sorted(voices, key=lambda v: v["voice"]),
            routes=sorted(routes),
            reason=sorted(why),
            **edition(loc, i, j, raw, base, ch[-1][3]),
        )
        doc["key"] = signature(doc)
        out.append(doc)
    print(len(out), Counter(tuple(x["routes"]) for x in out))
    return out


if __name__ == "__main__":
    os.umask(0o077)
    docs = extract()
    path = OUT / "packets.jsonl"
    data = "".join(encode(d) + "\n" for d in docs)
    if path.exists():
        assert path.read_text() == data
    else:
        path.write_text(data)
