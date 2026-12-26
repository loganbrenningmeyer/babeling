"""B.2 pronunciation-only rules. Never update reader text, receipts or choices."""

import csv
import gzip
import json
import re
import sqlite3
import subprocess
from bisect import bisect_right
from collections import defaultdict
from contextlib import closing
from itertools import groupby, pairwise

import catalog  # isort: skip
import quarantine  # isort: skip
from api.services.catalog_spelling import pane_digest, project
from prepare import verified
from repair_first import AMP, PINS, RUN, digest, require

HOME = catalog.default.parent / "audio-registry/consolidated"
OUT = HOME / "corrections"
PLAN = catalog.default / "phase-a5-2"
AUDIT = catalog.default / "phase-a5-5"


def rows(path):
    with path.open() as f:
        yield from map(json.loads, f)


def panes():
    releases = json.loads((catalog.default / "published.json").read_text())
    for (book, page), parts in groupby(
        rows(catalog.default / "split-audit/verified.jsonl"), lambda r: tuple(r[:2])
    ):
        release = releases[book]
        if page in release["view"]["skip"]:
            raise ValueError("Hidden page")
        meta = json.loads(verified(release["pin"]))["pages"][str(page)]
        pairs = json.loads(gzip.decompress(verified(meta)))["alignments"]
        for lang, group in groupby(parts, lambda r: r[2]):
            k, a = next((k, a) for k, a in pairs.items() if lang in k.split("-") and a)
            side = "src" if k.startswith(lang) else "tgt"
            p = a[side]
            if lang == release["lang"] and str(page) in release["edits"]:
                check, edits = release["edits"][str(page)]
                require(pane_digest(p) == check, "Edit drift")
                p = project(a, side, edits)[side]
            sha = pane_digest(p)
            for b, n, l, i, raw, cs, sents, offsets in group:
                base = cs[0][2]
                end = cs[-1][3]
                chunks = [p["words"][j] + p["spaces"][j] for j in range(base, end)]
                require(
                    "".join(chunks) == raw
                    and list(map(len, chunks)) == [y - x for x, y in pairwise(offsets)],
                    "Visible text drift",
                )
                yield (b, n, l, i), raw, cs, offsets, sha, release["pin"]["build"]


def project_chars(raw, lang):
    text = []
    owners = []
    for i, c in enumerate(raw):
        piece = AMP[lang] if c == "&" else c
        owners.extend([i] * len(piece))
        text.append(piece)
    s = "".join(text)
    return s.strip(), owners[len(s) - len(s.lstrip()) : len(s.rstrip())]


def map_sources():
    OUT.mkdir(exist_ok=True)
    for name, h in PINS.items():
        require(digest((catalog.default / name).read_bytes()) == h, "Source drift")
    with closing(
        sqlite3.connect((HOME / "original.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        targets = defaultdict(list)
        for (
            job,
            u,
            l,
            v,
            k,
            t,
            action,
            reading,
            b,
            p,
            lo,
            hi,
            a,
            z,
            _,
        ) in quarantine.worklist(db):
            require(action != "unclassified" and b, "Unresolved quarantine mapping")
            targets[b, p, l, lo].append((int(job), int(u), k, t, a, z, hi))
        spans = {
            (b, p, l, lo): (hi, u, t)
            for b, p, l, lo, hi, u, t in db.execute(
                "select book,page,s.lang,lo,hi,unit,u.text from spans s join units u on u.id=s.unit"
            )
        }
    with (OUT / "panes.csv").open("w") as f, (OUT / "mapped.jsonl").open("w") as out:
        writer = csv.writer(f)
        for loc, raw, cs, offsets, sha, build in panes():
            base = cs[0][2]
            lang = loc[2]
            writer.writerow([*loc, sha, build, digest(raw.encode()), base, cs[-1][3]])
            for start, unit, lo, hi in cs:
                if not unit:
                    continue
                key = (*loc[:3], lo)
                text, owners = project_chars(raw[start : offsets[hi - base]], lang)
                require(spans.pop(key) == (hi, unit, text), "Source span drift")
                for job, u, kind, t, a, z, end in targets.pop(key, []):
                    require(
                        hi == end and text[a:z] == t and (kind == "word" or unit == u),
                        "Invalid occurrence",
                    )
                    left = start + owners[a]
                    right = start + owners[z - 1] + 1
                    print(
                        json.dumps(
                            {
                                "job": job,
                                "location": loc,
                                "unit": unit,
                                "raw": raw,
                                "base": base,
                                "offsets": offsets,
                                "left": left,
                                "right": right,
                            },
                            ensure_ascii=False,
                        ),
                        file=out,
                    )
    require(not targets and not spans, "Incomplete coverage")


def group_range(raw, a, b):
    """Conservative enclosing expressions for the reviewed edition only."""
    t = raw[a:b]
    word = r"[^\W\d_]+(?:[’'\-][^\W\d_]+)*"
    if t in ("th", "nd", "st", "rd"):
        left, right = r"\d+\s*", ""
    elif t == "KONG":
        left, right = r"HONG\s+", ""
    elif t == "UU":
        left, right = r"EE\.\s*", r"\."
    elif t == "en":
        left, right = "", r"\s+bloc"
    elif t == "ci":
        left, right = r"Lu\.{4}", r"\.{4}gni\.{4}no"
    elif t == "re":
        left, right = r"you\s*[’\x27]", ""
    elif t == "qu":
        left, right = "", r"[’']" + word
    elif t in ("de", "des"):
        left = r"(?:M\.|" + word + r")\s+"
        right = r"\s+(?:la\s+)?(?:foie gras|" + word + r")"
    elif t == "Pittsburg-Fort-Wayne-Chicago-rail-road":
        return a, b
    else:
        return None
    before = re.search(left + r"\Z", raw[:a])
    after = re.match(right, raw[b:])
    return (before.start(), b + after.end()) if before and after else None


def tokens(r, a, b):
    return r["base"] + bisect_right(r["offsets"], a) - 1, r["base"] + bisect_right(
        r["offsets"], b - 1
    )


def rule(r, d):
    a, b = r["left"], r["right"]
    raw = r["raw"]
    t = raw[a:b]
    require(t == d["text"], "Visible selection differs")
    action = d["action"]
    detail = {
        "action": action,
        "source_unit": r["unit"],
        "hit_chars": [a, b],
        "hit_tokens": tokens(r, a, b),
    }
    if action == "group":
        g = group_range(raw, a, b)
        if g:
            a, b = g
            detail.update(expression=raw[a:b], status="needs_group_audio")
        else:
            detail.update(status="needs_range")
    elif action == "context_only":
        detail.update(
            status="suppress_isolated" if d["kind"] == "word" else "needs_narration"
        )
    elif action == "expand":
        reading = {
            "ft": "feet",
            "e’s": "ees",
            "r’s": "ars",
            "ST": "Saint",
            "St": "Saint",
        }.get(t)
        if t == "St" and raw[b:].startswith(".-Monika"):
            reading = "Sankt"
        if t == "St" and raw[b:].startswith(".—"):
            reading = None
        detail.update(status="check_expansion", suggested_reading=reading)
    elif action == "recover":
        detail.update(status="recover_word")
    elif action == "number":
        require(d["reading"], "Missing numeral reading")
        detail.update(status="check_number_audio", reading=d["reading"])
    else:
        raise ValueError(action)
    detail.update(chars=[a, b], tokens=tokens(r, a, b))
    return detail


def export():
    inputs = json.loads((HOME.parent / "handoff/manifest.json").read_text())["inputs"]
    for path, h in inputs.items():
        require(
            digest((catalog.ROOT / path).read_bytes()) == h, "Handoff changed: " + path
        )
    decisions = list(csv.DictReader((catalog.HERE / "quarantine.csv").open()))
    by_job = {int(d["job"]): d for d in decisions}
    require(len(by_job) == len(decisions), "Duplicate quarantine decision")
    with closing(
        sqlite3.connect((HOME / "original.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        excluded = list(
            db.execute(
                "select j.id,j.unit,u.lang,j.voice,u.kind,u.text from jobs j join units u on j.unit=u.id where j.state='excluded'"
            )
        )
        for j, u, l, v, k, t in excluded:
            by_job[j] = {
                "job": j,
                "unit": u,
                "lang": l,
                "voice": v,
                "kind": k,
                "text": t,
                "action": "excluded",
                "reading": "",
            }
    with (OUT / "jobs.csv").open("w") as f:
        w = csv.writer(f)
        for j, d in by_job.items():
            w.writerow(
                [
                    j,
                    d["unit"],
                    d["lang"],
                    d["voice"],
                    d["kind"],
                    d["text"],
                    d["action"],
                    d["reading"],
                ]
            )
    seen = set()
    with (OUT / "rules.csv").open("w") as f:
        w = csv.writer(f)

        def add(loc, bounds, mode, body, job=None):
            lo, hi = bounds
            require(lo < hi, "Empty range")
            w.writerow([*loc, lo, hi, mode, job, json.dumps(body, ensure_ascii=False)])

        for r in rows(OUT / "mapped.jsonl"):
            d = by_job[r["job"]]
            item = rule(r, d)
            seen.add(r["job"])
            add(r["location"], item["hit_tokens"], d["kind"], item, r["job"])
        require(seen == {int(d["job"]) for d in decisions}, "Quarantine coverage")
        for r in rows(PLAN / "overlay.jsonl"):
            loc = r["location"]
            for g in r["groups"]:
                add(loc, g["tokens"], "sentence", {**g, "source_sha": r["source_sha"]})
            for i, edit in r["edits"].items():
                a, b, s = edit
                group = next(
                    g for g in r["groups"] if g["chars"][0] <= a and b <= g["chars"][1]
                )
                add(
                    loc,
                    group["tokens"],
                    "edit",
                    {
                        "finding": i,
                        "chars": [a, b],
                        "reading": s,
                        "source_sha": r["source_sha"],
                    },
                )
            for word in r["words"]:
                add(loc, word["tokens"], "word_owner", word)
        for r in rows(AUDIT / "source-repairs.jsonl"):
            for i, part in enumerate(r["parts"]):
                add(
                    part["location"],
                    part["tokens"],
                    "source_review",
                    dict(**r, part=i, source_sha=part["source_sha"]),
                )
        for r in rows(AUDIT / "reconciled/decisions.jsonl"):
            add(r["location"], r["tokens"], "acoustic", r, r["job"])
        for r in rows(AUDIT / "approved.jsonl"):
            add(r["location"], r["tokens"], "approved_cut", r, r["job"])
        for r in rows(catalog.default / "status-reconciliation/word_gaps.jsonl"):
            for ref in r["occurrences"]:
                add(ref[:4], ref[4:6], "word_gap", r)
    with (OUT / "holds.csv").open("w") as f:
        w = csv.writer(f)
        for r in rows(PLAN / "holds.jsonl"):
            w.writerow([*r["location"], r["source_sha"], json.dumps(r["reasons"])])
    files = ["panes", "jobs", "rules", "holds"]
    key = catalog.key(
        "corrections-v1",
        RUN,
        inputs,
        *[digest((OUT / (name + ".csv")).read_bytes()) for name in files],
    )
    with (OUT / "version.csv").open("w") as f:
        csv.writer(f).writerow([key, RUN, json.dumps(inputs)])
    print(key)


def apply():
    map_sources()
    export()
    subprocess.run(
        [str(catalog.HERE / "local-db"), "-f", str(catalog.HERE / "corrections.sql")],
        cwd=OUT,
        check=True,
    )


if __name__ == "__main__":
    apply()
