"""Build deterministic per-book shadow manifests. All sample coordinates are raw."""

import catalog  # isort: skip

import gzip
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import pairwise

from prepare import default, digest
from repair_first import WORD, prompt, require

import process_keyed as k
from mfa_provider import Provider
from migration_media import HOME, OUT, db


def js(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def stream(path):
    return map(json.loads, path.open())


def row(f, *fields):
    f.write("\t".join("~" if x is None else str(x) for x in fields) + "\n")


def setup():
    global jobs, spans, quiet, con, legacy, old, muted, wh, current, profile, head, pub
    jobs = {
        (c, j): (h, l, v, kind, t, u, a, key, n)
        for c, j, h, l, v, kind, t, u, a, key, n, b in stream(OUT / "receipts.jsonl")
    }
    quiet = {h: g for c, j, h, n, g, error in stream(OUT / "media.jsonl") if g}
    spans = defaultdict(list)
    for b, n, l, lo, hi, sids, u in stream(OUT / "spans.jsonl"):
        spans[b, n, l].append((lo, hi, u))
    pub = json.loads((default / "published.json").read_bytes())
    head = json.loads((OUT / "head.json").read_bytes())
    profile = hashlib.file_digest((OUT / "checks.tsv").open("rb"), "sha256").hexdigest()
    con = db("mfa-only/mfa345.db")
    old = db("hold-replay/italian_keys/mfa345.db")
    current = db("migration21/retry/mfa345.db")
    muted = {
        h
        for h, r in json.loads(
            (HOME / "hold-replay/italian_keys/phone-check.json").read_bytes()
        ).items()
        if not r["phones"]
    }
    wh = {}
    for path in ["phase-a5-3/marks", "phase-a5-5/base/marks"]:
        for r in stream(default / (path + ".jsonl")):
            if r.get("marks"):
                wh[r["job"], r["master"]] = r["marks"]
    for f in (
        HOME / "hold-replay/italian_keys/independent_v1/whisper_trial/marks"
    ).glob("*.json"):
        r = json.loads(f.read_bytes())
        if r.get("marks"):
            wh[f.stem] = r
    legacy = defaultdict(list)
    for h, v, t in con.execute("select master,voice,transcript from failure"):
        legacy[h].append(v)


@lru_cache(4000)
def alignment(c, j, h, v, t):
    rid = Provider.key(h, v, t)
    for conn, key in [(current, k.KeyedProvider.key(h, v, t)), (old, rid), (con, rid)]:
        if conn is old and h in muted:
            continue
        rec = conn.execute(
            "select marks,source from alignment where id=?", (key,)
        ).fetchone()
        if rec and (marks := json.loads(rec[0])):
            return "mfa", marks, catalog.key(key, rec[1], marks)
    local = OUT / "whisper" / (h + ".json")
    if local.exists():
        wh[h] = json.loads(local.read_bytes())
    marks = wh.get((j, h)) if c == "original" else None
    if h in wh:
        r = wh[h]
        if r["id"] == catalog.key((c, j, h), v, t, r["model"]):
            marks = r["marks"]
    if marks:
        return "whisper-base", marks, catalog.key("base", h, v, t, marks)
    return None, None, None


def edge(i, m, n, h):
    if i == 0:
        return 0, "whole"
    if i == len(m):
        return n, "whole"
    a, b = round(m[i - 1][1] * 24000), round(m[i][0] * 24000)
    mid = (a + b) // 2
    # Keep a pause inside the two adjacent words' onset/end envelope.
    left = max(round(m[i - 1][0] * 24000) + 1, b - 7680)
    right = min(round(m[i][1] * 24000) - 1, b + 3360)
    candidates = [
        (max(x, left), min(y, right))
        for x, y in quiet.get(h, [])
        if min(y, right) - max(x, left) >= 1920 and x <= b + 960 and y >= a - 960
    ]
    if len(candidates) == 1:
        return sum(candidates[0]) // 2, "pause"
    return mid, "midpoint"


def extract(loc, base, chunks, a, b, ref, job):
    h, l, v, _kind, t, unit, _, _, n = job
    hits = [(u, z) for u, z, id in spans[loc] if id == unit and u <= a < b <= z]
    if len(hits) != 1:
        return "span_mismatch"
    u, z = hits[0]
    raw = "".join(chunks[u - base : z - base])
    if u < base or prompt(raw, l) != t:
        return "transcript_mismatch"
    # Compute ownership from the ordered source occurrence, never text.find.
    words = list(WORD.finditer(raw))
    if [prompt(w[0], l) for w in words] != WORD.findall(t):
        return "normalization"
    owners = [i for i in range(u, z) for _ in chunks[i - base]]
    mapping = []
    for i, w in enumerate(words):
        x, y = owners[w.start()], owners[w.end() - 1] + 1
        if x >= b or y <= a:
            continue
        if x < a or y > b:
            return "split_word"
        if mapping and x < mapping[-1][1]:
            mapping[-1][1:] = [max(y, mapping[-1][1]), mapping[-1][2], i + 1]
        else:
            mapping.append([x, y, i, i + 1])
    if not mapping:
        return "silent"
    lo, hi = mapping[0][2], mapping[-1][3]
    method, m, sha = alignment(*ref, v, t)
    if m is None:
        return "alignment_retry" if v in legacy.get(h, []) else "alignment_pending"
    if (
        len(m) != len(words)
        or not all(0 <= x <= y <= n / 24000 + 0.05 for x, y, _ in m)
        or any(x[1] > y[0] for x, y in pairwise(m))
    ):
        return "invalid_alignment"
    start, left = edge(lo, m, n, h)
    end, right = edge(hi, m, n, h)
    if (
        not 0 <= start < end <= n
        or start > round(m[lo][1] * 24000)
        or end < round(m[hi - 1][0] * 24000)
    ):
        return "unsafe_range"
    types = {left, right} - {"whole"}
    how = next(iter(types)) if len(types) == 1 else "mixed"
    info = {
        "transcript": digest(t.encode()),
        "normalization": catalog.key("reader-words-v1", WORD.pattern, WORD.findall(t)),
        "alignment": sha,
        "edges": [left, right],
    }
    return [start, end, how, method, lo, hi, js(mapping), js(info)]


exact = {}
parents = {}


def reassess(book, page, lang, base, chunks, a, b, voice, item):
    # A B3 paragraph flag is not evidence against the individual recording.
    if item.get("checks") or item.get("state") not in ("paragraph_hold", None):
        return item
    t = prompt("".join(chunks[a - base : b - base]), lang)
    if not WORD.search(t):
        return {"state": "silent"}
    ref = item.get("take") or item.get("parent")
    if ref and jobs[tuple(ref[:2])][4] == t:
        return {"state": "process", "take": ref, "text": t}
    if (voice, t) in exact:
        return {"state": "process", "take": exact[voice, t], "text": t}
    candidates = [
        parents.get((voice, u))
        for x, y, u in spans[book, page, lang]
        if x <= a < b <= y
    ]
    if len(candidates) == 1 and candidates[0]:
        return {"state": "needs_isolation", "parent": candidates[0], "text": t}
    return {"state": "needs_whole_take"}


def export(book, recheck=False):
    require(not (OUT / (book + ".manifest.json")).exists(), "use a fresh revision")
    pin = pub[book]["pin"]
    counts = Counter()
    unitfile = OUT / (book + ".units.gz")
    plans = OUT / (book + ".plans.gz")
    with (
        gzip.open(unitfile, "wt", compresslevel=1) as uf,
        gzip.open(plans, "wt", compresslevel=1) as pf,
        gzip.open(OUT / (book + ".pane.gz")) as src,
    ):
        for name, page, lang, i, par, ph, units, chunks, rows in map(json.loads, src):
            require(name == book, "book")
            base = units[0][3]
            for uid, sid, kind, a, b, th in units:
                row(
                    uf,
                    uid,
                    (pin["release"] or pin["sha256"]),
                    pin["build"],
                    book,
                    lang,
                    page,
                    ph,
                    par,
                    sid,
                    kind,
                    a,
                    b,
                    th,
                )
                counts["units"] += 1
            for r in sorted(rows, key=lambda x: x["voice"]):
                voice = r["voice"]
                items = {
                    (kind, *x["tokens"]): x
                    for kind, arr in [
                        ("word", r["words"]),
                        ("sentence", r["sentences"]),
                        ("paragraph", [r["paragraph"]]),
                    ]
                    for x in arr
                }
                previous = {}
                for uid, sid, kind, a, b, th in units:
                    item = items.get((kind, a, b), {})
                    protected = set(r["holds"] or []) - {"hold", "timing"}
                    if (
                        recheck
                        and kind == "sentence"
                        and not protected
                        and not r["edits"]
                        and not any(
                            (s.get("checks") or s["state"] == "receipt_hold")
                            and s["tokens"][0] < b
                            and s["tokens"][1] > a
                            for s in r["sentences"]
                        )
                    ):
                        item = reassess(
                            book, page, lang, base, chunks, a, b, voice, item
                        )
                    state = item.get("state", "reader_span")
                    ref = item.get("take") or item.get("parent")
                    mode = "sequence" if kind == "paragraph" and not ref else "direct"
                    why = state
                    args = [None] * 8
                    c = j = h = key = None
                    if mode == "sequence":
                        why = "ok"
                    elif ref:
                        c, j, h = ref
                        job = jobs[c, j]
                        sha, l, v, knd, t, _unit, _attempt, key, n = job
                        require(
                            (sha, l, v, knd == "word")
                            == (h, lang, voice, kind == "word"),
                            "wrong take",
                        )
                        raw = prompt("".join(chunks[a - base : b - base]), lang)
                        if kind == "sentence" and state in (
                            "listen",
                            "process_cut",
                            "needs_isolation",
                            "neighbor_review",
                        ):
                            mode = "extract"
                        if state not in (
                            "listen",
                            "process_cut",
                            "needs_isolation",
                            "neighbor_review",
                            "process",
                            "retry_review",
                        ):
                            pass
                        elif kind == "word" and item.get("text") != t:
                            why = "word_mismatch"
                        elif kind != "word" and raw != item.get("text", t):
                            why = "text_revision"
                        elif mode == "direct" and kind != "word" and t != raw:
                            why = "transcript_mismatch"
                        elif mode == "direct":
                            args = [0, n, "whole", "none", None, None, None, "{}"]
                            why = "ok"
                        else:
                            part = extract(
                                (book, page, lang), base, chunks, a, b, ref, job
                            )
                            if isinstance(part, str):
                                why = part
                            else:
                                if h in previous:
                                    last, last_end = previous[h]
                                    require(
                                        last_end <= part[0]
                                        and (last != a or last_end == part[0]),
                                        "unsafe neighbor",
                                    )
                                previous[h] = (b, part[1])
                                args = part
                                why = "ok"
                    counts[kind + "." + mode + "." + why] += 1
                    row(pf, uid, voice, mode, why, c, j, h, key, *args)
    hashes = []
    for p in (unitfile, plans):
        with gzip.open(p) as f:
            hashes.append(hashlib.file_digest(f, "sha256").hexdigest())
    spec = ["legacy-raw-v1", book, *head, profile, *hashes, 160]
    batch = catalog.key(*spec)
    (OUT / (book + ".manifest.json")).write_text(
        js({"batch": batch, "spec": spec, "counts": counts})
    )
    print(book, counts, flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    setup()
    for b in sys.argv[1:]:
        export(b)
