"""Private paired fallback trial on the fixed Italian hold cohort."""

import itertools
import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import italian_render as ir
import reassess_italian as a
from italian_render import p

BASE = a.OUT
OUT = BASE / "whisper_trial"
CACHE = OUT / "marks"
review = BASE / "listening/logan-review-2026-12-22.json"


def inputs():
    old = a.verified(BASE)
    missing = {
        json.loads(l)["master"]
        for l in (a.BASE / "alignment-failures.jsonl").read_text().splitlines()
    }
    muted = {
        h
        for h, r in json.loads((a.BASE / "phone-check.json").read_bytes()).items()
        if not r["phones"]
    }
    reasons = Counter()
    rows = []
    for data in a.cohort():
        name = a.key(data)
        row = data[3]
        items = row["words"] + row["sentences"] + [row["paragraph"]]
        patch = json.loads((a.PATCH / name).read_bytes())
        held = {}
        for x in patch["changes"]:
            i = x["index"]
            if (name, i) in old:
                continue
            h = p.candidate(items[i])[2]
            why = (
                "missing_alignment"
                if h in missing
                else "no_speech_phones"
                if h in muted
                else x["reason"]
            )
            held[i] = why
            reasons[why] += 1
        if held:
            rows.append(
                (
                    data,
                    held,
                    {
                        x["index"]: old[name, x["index"]]
                        for x in patch["changes"]
                        if (name, x["index"]) in old
                    },
                )
            )
    p.require(
        dict(reasons) == json.loads((BASE / "report.json").read_bytes())["remaining"],
        "baseline drift",
    )
    return rows


def sources(row, held):
    items = row["words"] + row["sentences"] + [row["paragraph"]]
    for i in held:
        c, j, h = ref = p.candidate(items[i])
        v = row["voice"]
        rec = (
            ir.receipts[c]
            .execute(
                """select u.text from jobs j join units u on j.unit=u.id
            where j.id=? and j.sha=? and j.voice=? and j.state='accepted' and j.attempt<2 and u.lang='it'""",
                (j, h, v),
            )
            .fetchone()
        )
        p.require(rec, "receipt mismatch")
        yield ref, v, rec[0]


def align(job):
    ref, v, t, source, model = job
    h = ref[2]
    path = CACHE / (h + ".json")
    ident = p.catalog.key(ref, v, t, model)
    if path.exists():
        p.require(json.loads(path.read_bytes())["id"] == ident, "identity drift")
        return "cached"
    p.require(p.digest(source.read_bytes()) == h, "master drift")
    x, s = p.sf.read(source)
    p.require(s == p.RATE and x.ndim == 1, "audio format")
    try:
        marks = p.marks_for(x, "it", t)
        p.require(
            len(marks) == len(p.align.pattern.findall(t)) and len(marks) > 0,
            "word_count",
        )
        p.require(
            all(0 <= b <= e <= len(x) / s + 0.05 for b, e, _ in marks)
            and all(m[1] <= n[0] for m, n in itertools.pairwise(marks)),
            "invalid_intervals",
        )
        error = None
    except ValueError as exc:
        error = str(exc)
        marks = None
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"id": ident, "marks": marks, "error": error, "model": model})
    )
    tmp.replace(path)
    return error or "ok"


def generate():
    os.umask(0o077)
    CACHE.mkdir(parents=True, exist_ok=True)
    ir.init(OUT)
    model = p.digest(p.align.MODEL.read_bytes())
    jobs = {}
    for data, held, _ in inputs():
        for ref, v, t in sources(data[3], held):
            c, _j, h = ref
            source = p.review.stores[c] / h[:2] / h[2:4] / (h + ".flac")
            job = (ref, v, t, source, model)
            p.require(jobs.setdefault(h, job) == job, "master collision")
    print("masters", len(jobs), flush=True)
    counts = Counter()
    with ProcessPoolExecutor(3) as pool:
        for i, result in enumerate(pool.map(align, jobs.values(), chunksize=4), 1):
            counts[result] += 1
            if i % 100 == 0:
                print(i, counts, flush=True)
    print(counts)


if __name__ == "__main__":
    generate()
