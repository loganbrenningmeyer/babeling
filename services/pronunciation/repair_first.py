"""Build an offline Audio First repair manifest. No enqueue, publication or audio writes."""

import argparse
import csv
import hashlib
import io
import itertools
import json
import re
import sqlite3
import tempfile
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from prepare import default

# These digests bind the rules to the reviewed edition, not merely to numeric IDs.
RUN = "800d405d24ed3aa1655b9fa124005653432cb505f9809fb9b0c4747d9b659c31"
PINS = {
    "published.json": "2e92a80a806d343b9242a45a6d2dbb67406556ee940ffb900e184a331ecf4717",
    "split-audit/verified.jsonl": "973fd0091efccc7bbf0f83adf2840272c4e3d10ac0c1da8c1f0698e0b73de898",
    "split-audit/boundaries.csv": "2c319b5104642fb5cccf311a54019b90f61dea1fdca0dd5e74baebe0a7e604b7",
}
GERMAN = {
    114602: "58447a78dadd60968723892a75e57d99b37d900cd796a558f93199d7185fdefb",
    172365: "4e8fe2bf6811fa3d1fad49f3f6a44478a0343cef7ed80894a4b4a55419af5c8f",
}
WORD = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*|&|\d+")
AMP = {"en": "and", "de": "und", "es": "y", "it": "e", "fr": "et"}
AUTO = {
    "inside_word",
    "soft_hyphen",
    "combining_accent",
    "foreign_debris",
    "dropped_punctuation",
    "detached_punctuation",
}
PRIORITY = AUTO | {
    "prose_break",
    "ship_article",
    "name_cut",
    "spaced_word",
    "missing_space",
    "sentence_abbreviated title",
    "brace_review",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prompt(raw, lang):
    return raw.strip().replace("&", AMP[lang])


def clean(uid, text, issue):
    if issue == "foreign_debris":
        if GERMAN.get(uid) == digest(text.encode()):
            return text.partition("}")[0]
        return None
    if issue == "soft_hyphen":
        return re.sub(r"(?<=[^\W\d_])\xad(?=[^\W\d_])", "", text)
    if issue == "combining_accent":
        return unicodedata.normalize("NFC", text)
    return None


def recut(raw, offsets, sentences, cut, lang):
    """Local offsets include both endpoints. Never change the outside edges."""
    if cut in sentences or not any(
        m.start() < cut < m.end() for m in WORD.finditer(raw)
    ):
        return None
    options = []
    for j, i in enumerate(offsets[1:-1], 1):
        if not raw[i - 1].isspace() or any(
            min(cut, i) <= s <= max(cut, i) for s in sentences
        ):
            continue
        a, b = prompt(raw[:i], lang), prompt(raw[i:], lang)
        if not a or not b or max(len(a), len(b)) > 260:
            continue
        # Only existing clause punctuation. Do not cut numeric groups or start on punctuation.
        if a[-1] not in ",;:" or not b[0].isalpha() or a[-2:-1].isdigit():
            continue
        if min(len(WORD.findall(a)), len(WORD.findall(b))) < 3:
            continue
        if WORD.findall(a) + WORD.findall(b) != WORD.findall(prompt(raw, lang)):
            continue
        options.append((abs(i - cut), j))
    options.sort()
    if not options or len(options) > 1 and options[0][0] == options[1][0]:
        return None
    return options[0][1]


def snapshot(root):
    with closing(
        sqlite3.connect((root / "queue.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("pragma query_only=on")
        db.execute("begin")
        require(
            db.execute("select value from meta where key='signature'").fetchone()
            == (RUN,),
            "Wrong run",
        )
        stamp = datetime.now(UTC).isoformat()
        spans = {
            (b, n, l, lo): (hi, u)
            for b, n, l, lo, hi, u in db.execute(
                "select book,page,lang,lo,hi,unit from spans"
            )
        }
        require(
            len(spans) == db.execute("select count(*) from spans").fetchone()[0],
            "Duplicate span",
        )
        units = {
            u: (l, k, t)
            for u, l, k, t in db.execute("select id,lang,kind,text from units")
        }
        jobs = defaultdict(list)
        # Keep all passage receipts, and only exceptions for the much larger word inventory.
        for (
            u,
            j,
            v,
            state,
            a,
            sha,
        ) in db.execute("""select unit,id,voice,state,attempt,sha from jobs
            where kind='passage' or state!='accepted' order by id"""):
            jobs[u].append((j, v, state, a, sha))
        voices = defaultdict(set)
        for l, v in db.execute(
            "select distinct lang,voice from jobs j join units u on j.unit=u.id"
        ):
            voices[l].add(v)
        word_ids = {
            u: ids
            for u, ids in db.execute("""select j.unit,group_concat(j.id)
            from jobs j where j.kind='word' group by j.unit""")
        }
    return stamp, spans, units, jobs, voices, word_ids


def location(row):
    return row["book"], int(row["page"]), row["lang"], int(row["par"])


def affected(row):
    return tuple(
        dict.fromkeys(int(row[k]) for k in ("left_unit", "right_unit") if row[k])
    )


def repair(row, raw, cs, sents, offsets, units):
    issue = row["issue"]
    ids = affected(row)
    lang = row["lang"]
    start = cs[0][2]
    spans = {u: (lo, hi) for _, u, lo, hi in cs if u}
    if not ids or not set(ids) <= spans.keys():
        return None
    lo, hi = spans[ids[0]][0], spans[ids[-1]][1]

    def pos(token):
        return offsets[token - start]

    def original(a, b):
        return prompt(raw[pos(a) : pos(b)], lang)

    def span(a, b, text):
        return {
            "lo": a,
            "hi": b,
            "source": original(a, b),
            "text": text,
            "words": WORD.findall(text),
        }

    if issue in ("soft_hyphen", "combining_accent", "foreign_debris"):
        text = original(lo, hi)
        result = clean(ids[0], text, issue)
        if len(ids) != 1 or not result or result == text:
            return None
        return [span(lo, hi, result)]
    cut = int(row["char_offset"])
    if pos(spans[ids[0]][1]) != cut:
        return None
    if issue == "dropped_punctuation":
        # Only append an unvoiced terminal mark if it still fits, never drop quotes or move words.
        last = cs[-1]
        if last[0] != cut or last[1] or raw[cut:].strip() not in (".", "!", "?", "…"):
            return None
        hi = last[3]
        text = original(lo, hi)
        if len(text) > 260 or WORD.findall(text) != WORD.findall(units[ids[0]][2]):
            return None
        return [span(lo, hi, text)]
    if len(ids) != 2 or spans[ids[0]][1] != spans[ids[1]][0]:
        return None
    if issue == "inside_word":
        a, z = pos(lo), pos(hi)
        j = recut(
            raw[a:z],
            [x - a for x in offsets[lo - start : hi - start + 1]],
            [s - a for s in sents],
            cut - a,
            lang,
        )
        if j is None:
            return None
        mid = lo + j
    elif issue == "detached_punctuation":
        mid = spans[ids[0]][1] + 1
        if mid >= hi or cut in sents:
            return None
        mark = raw[cut : pos(mid)]
        if (
            mark.strip() not in (".", ",", ";", ":", "!", "?")
            or not mark[-1:].isspace()
        ):
            return None
        if (
            len(WORD.findall(original(mid, hi))) < 3
            or not original(mid, hi)[:1].isalpha()
            or len(original(lo, mid)) > 260
        ):
            return None
    else:
        return None
    result = [span(a, b, original(a, b)) for a, b in [(lo, mid), (mid, hi)]]
    if [w for p in result for w in p["words"]] != WORD.findall(original(lo, hi)):
        return None
    return result


def csv_file(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields.split())
        writer.writerows(rows)


def build(root, out):
    files = {}
    for name, sha in PINS.items():
        data = (root / name).read_bytes()
        require(digest(data) == sha, "Unexpected input: " + name)
        files[name] = data
    stamp, spans, units, jobs, voices, word_ids = snapshot(root)
    uses = Counter(u for hi, u in spans.values())
    words = {(l, t): u for u, (l, k, t) in units.items() if k == "word"}

    flags = list(
        csv.DictReader(io.StringIO(files["split-audit/boundaries.csv"].decode()))
    )
    byloc = defaultdict(list)
    touches = Counter()
    for i, r in enumerate(flags, 1):
        byloc[location(r)].append((i, r))
        touches.update(affected(r))
    blocked = {
        u
        for u, rows in jobs.items()
        if any(
            st in ("quarantine", "excluded", "held") or (st == "accepted" and a >= 2)
            for _, _, st, a, _ in rows
        )
    }
    existing = {key: u for u, key in units.items()}
    plans = {}
    holds = {}
    intact = Counter()
    fragments = set()
    gaps = {}
    numbers = Counter()
    debris_words = set()
    changed = set()
    reuse = []
    normalized = []
    for line in files["split-audit/verified.jsonl"].splitlines():
        b, n, l, k, raw, cs, sents, offsets = json.loads(line)
        loc = (b, n, l, k)
        base = cs[0][2]
        require(
            offsets[0] == 0
            and offsets[-1] == len(raw)
            and all(x < y for x, y in itertools.pairwise(offsets)),
            f"Invalid offsets {loc}",
        )
        for i, u, lo, hi in cs:
            require(offsets[lo - base] == i, "Token drift")
            text = prompt(raw[i : offsets[hi - base]], l)
            if not u:
                require(not WORD.search(text), "Unexpected silent text")
                continue
            require(
                spans.pop((b, n, l, lo)) == (hi, u)
                and units[u] == (l, "passage", text),
                "Queue drift",
            )
            if u in GERMAN:
                require(clean(u, text, "foreign_debris"), "Unrecognized German suffix")
                debris_words.update(
                    (l, w) for w in WORD.findall(text.partition("}")[2])
                )
        cuts = {i for i, *_ in cs[1:]}
        for m in WORD.finditer(raw):
            w = prompt(m[0], l)
            if w.isdigit():
                numbers[l, w] += 1
                continue
            intact[l, w] += 1
            for i in cuts:
                if m.start() < i < m.end():
                    fragments.update(
                        (l, x)
                        for part in (raw[m.start() : i], raw[i : m.end()])
                        for x in WORD.findall(part)
                    )
                    if (l, w) not in words:
                        gaps[l, w] = loc
        for index, r in byloc.pop(loc, []):
            ids = affected(r)
            reason = "Requires linguistic, layout or listening review"
            if r["issue"] in AUTO:
                if any(touches[u] != 1 or uses[u] != 1 or u in blocked for u in ids):
                    reason = "Overlapping flag, shared unit or unresolved receipt"
                elif any({v for j, v, *_ in jobs[u]} != voices[l] for u in ids):
                    reason = "Missing voice coverage"
                elif r["issue"] == "foreign_debris" and l != "de":
                    reason = "Verify existing Spanish spoken override and timing before reuse"
                else:
                    result = repair(r, raw, cs, sents, offsets, units)
                    if result:
                        matches = [
                            existing.get((l, "passage", p["text"])) for p in result
                        ]
                        if any(matches):
                            holds[index] = (
                                "Existing passage matches corrected text. Check reuse and timing"
                            )
                            for part, match in zip(result, matches, strict=True):
                                if match:
                                    reuse.append(
                                        (
                                            "passage",
                                            *loc,
                                            part["text"],
                                            match,
                                            " ".join(str(j) for j, *_ in jobs[match]),
                                        )
                                    )
                            continue
                        require(
                            not changed.intersection(ids), "Overlapping replacements"
                        )
                        require(
                            all(p["words"] and len(p["text"]) <= 260 for p in result),
                            "Invalid prompt",
                        )
                        if r["issue"] in ("soft_hyphen", "combining_accent"):
                            # Only the audited spelling can add a standalone lookup.
                            w = r["detail"]
                            require(
                                w in result[0]["words"], "Normalization disagreement"
                            )
                            normalized.append((*loc, w, words.get((l, w))))
                            if (l, w) not in words:
                                gaps[l, w] = loc
                            fragments.update(
                                (l, z)
                                for z in set(WORD.findall(result[0]["source"]))
                                - set(result[0]["words"])
                            )
                        changed.update(ids)
                        plans[index] = {
                            "location": loc,
                            "issue": r["issue"],
                            "units": ids,
                            "parts": result,
                        }
                        continue
                    reason = (
                        "No permitted local edit within length and token constraints"
                    )
            holds[index] = reason
    require(
        not spans and not byloc and len(plans) + len(holds) == len(flags),
        "Incomplete coverage",
    )
    require(
        not changed.intersection(u for i in holds for u in affected(flags[i - 1])),
        "Held unit leaked",
    )
    # Build isolated keys only from whole lexical matches, never from partial passage strings.
    requests = {}

    def request(lang, kind, text, ref):
        for voice in sorted(voices[lang]):
            key = digest(
                json.dumps([RUN, lang, kind, voice, text], ensure_ascii=False).encode()
            )
            entry = requests.setdefault(
                key,
                {
                    "id": key,
                    "lang": lang,
                    "kind": kind,
                    "voice": voice,
                    "text": text,
                    "references": [],
                    "after_synthesis": "manual_review",
                },
            )
            entry["references"].append(ref)

    for i, p in sorted(plans.items()):
        for j, part in enumerate(p["parts"]):
            request(p["location"][2], "passage", part["text"], [i, j])
    held_words = {
        (flags[i - 1]["lang"], flags[i - 1]["detail"]): i
        for i in holds
        if flags[i - 1]["issue"] == "inside_word"
    }
    gap_actions = []
    for (l, w), loc in sorted(gaps.items()):
        require(WORD.fullmatch(w) and (l, w) not in words, "Invalid word request")
        if (l, w) in held_words:
            gap_actions.append((*loc, w, "hold", held_words[l, w]))
            continue
        alternate = w.replace("’", "'") if "’" in w else w.replace("'", "’")
        other = words.get((l, alternate))
        if other:
            gap_actions.append((*loc, w, "reuse_review", ""))
            reuse.append(("word", *loc, w, other, word_ids[other]))
            continue
        gap_actions.append((*loc, w, "stage", ""))
        request(l, "word", w, list(loc))
    csv_file(
        out / "word_gaps.csv",
        "book page lang par word disposition held_finding",
        gap_actions,
    )
    csv_file(
        out / "reuse_review.csv",
        "kind book page lang par desired_text candidate_unit candidate_jobs",
        reuse,
    )
    csv_file(
        out / "normalized_words.csv",
        "book page lang par word existing_unit",
        normalized,
    )
    with (out / "requests.jsonl").open("w") as f:
        for entry in requests.values():
            print(json.dumps(entry, ensure_ascii=False), file=f)
    (out / "repairs.json").write_text(json.dumps(plans, ensure_ascii=False, indent=2))
    csv_file(
        out / "manual.csv",
        "priority finding reason " + " ".join(flags[0]) + " jobs",
        (
            (
                1 if r["issue"] in PRIORITY else 2,
                i,
                holds[i],
                *r.values(),
                " ".join(str(j) for u in affected(r) for j, *_ in jobs[u]),
            )
            for i, r in sorted(
                enumerate(flags, 1), key=lambda x: (x[1]["issue"] not in PRIORITY, x[0])
            )
            if i in holds
        ),
    )
    csv_file(
        out / "receipts.csv",
        "unit job voice state attempt master disposition original_text",
        (
            (
                u,
                j,
                v,
                st,
                a,
                sha,
                "replacement_candidate" if u in changed else "hold",
                units[u][2],
            )
            for u in sorted(touches.keys() | blocked)
            for j, v, st, a, sha in jobs[u]
        ),
    )
    csv_file(
        out / "exceptions.csv",
        "unit job voice state attempt master issue text",
        (
            (
                u,
                j,
                v,
                st,
                a,
                sha,
                "retry_join_review" if st == "accepted" else st,
                units[u][2],
            )
            for u in sorted(blocked)
            for j, v, st, a, sha in jobs[u]
            if st in ("quarantine", "held", "excluded") or st == "accepted" and a >= 2
        ),
    )
    csv_file(
        out / "word_review.csv",
        "issue lang text unit occurrences jobs",
        (
            (
                reason,
                l,
                w,
                words.get((l, w)),
                intact[l, w],
                word_ids.get(words.get((l, w)), ""),
            )
            for reason, keys in [("fragment", fragments), ("debris", debris_words)]
            for l, w in sorted(keys)
        ),
    )
    csv_file(
        out / "number_review.csv",
        "lang digits occurrences",
        ((*key, n) for key, n in sorted(numbers.items())),
    )
    counts = Counter(p["issue"] for p in plans.values())
    summary = {
        "run": RUN,
        "planner": digest(Path(__file__).read_bytes()),
        "snapshot_utc": stamp,
        "pins": PINS,
        "findings": len(flags),
        "staged": counts,
        "held": Counter(flags[i - 1]["issue"] for i in holds),
        "requests": Counter(r["kind"] for r in requests.values()),
        "existing_jobs": Counter(st for u in changed for _, _, st, *_ in jobs[u]),
        "hashes": {p.name: digest(p.read_bytes()) for p in sorted(out.iterdir())},
    }
    (out / "manifest.json").write_text(json.dumps(summary, indent=2))
    verify(out)
    print(stamp, counts, summary["requests"], len(holds), "held")


def verify(out):
    """Reconcile serialized actions with the pinned findings and original receipts."""
    meta = json.loads((out / "manifest.json").read_text())
    require(meta["run"] == RUN and meta["pins"] == PINS, "Unexpected run")
    for name, sha in meta["hashes"].items():
        require(digest((out / name).read_bytes()) == sha, "Changed artifact: " + name)

    def rows(name):
        with (out / name).open(newline="") as f:
            return list(csv.DictReader(f))

    plans = json.loads((out / "repairs.json").read_text())
    held = rows("manual.csv")
    hold_ids = {r["finding"] for r in held}
    require(
        len(held) == len(hold_ids)
        and not hold_ids.intersection(plans)
        and hold_ids | plans.keys() == set(map(str, range(1, meta["findings"] + 1))),
        "Finding lost or duplicated",
    )
    blocked = {u for r in held for u in affected(r)}
    receipts = defaultdict(dict)
    for r in rows("receipts.csv"):
        receipts[int(r["unit"])][r["voice"]] = r
    word_keys = {
        (r["lang"], r["word"])
        for r in rows("word_gaps.csv")
        if r["disposition"] == "stage"
    }
    expected = set()
    for i, p in plans.items():
        ids = p["units"]
        require(
            p["issue"] in AUTO and not blocked.intersection(ids),
            "Unexpected or held action",
        )
        parts = p["parts"]
        require(
            all(a["hi"] == b["lo"] for a, b in itertools.pairwise(parts)),
            "Noncontiguous replacement",
        )
        for j, part in enumerate(parts):
            require(
                0 < len(part["text"]) <= 260
                and part["lo"] < part["hi"]
                and WORD.findall(part["text"]) == part["words"],
                "Invalid replacement",
            )
            for v in receipts[ids[0]]:
                require(
                    all(
                        receipts[u][v]["disposition"] == "replacement_candidate"
                        for u in ids
                    ),
                    "Held receipt",
                )
                expected.add((int(i), j, v, part["text"]))
    found_words = set()
    found = set()
    seen = set()
    with (out / "requests.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            key = (r["lang"], r["kind"], r["voice"], r["text"])
            require(
                key not in seen and r["after_synthesis"] == "manual_review",
                "Duplicate or unguarded request",
            )
            seen.add(key)
            if r["kind"] == "passage":
                for i, j in r["references"]:
                    found.add((i, j, r["voice"], r["text"]))
            else:
                found_words.add((r["lang"], r["text"]))
                require(
                    r["kind"] == "word" and WORD.fullmatch(r["text"]),
                    "Bad isolated word",
                )
    require(found_words == word_keys, "Unexpected or missing word")
    require(expected == found, "Unexpected or missing take")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path, help="New directory for offline review")
    dest = cli.parse_args().destination.resolve()
    if dest.exists():
        cli.error("Choose a fresh directory to preserve prior reviews")
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        build(default, Path(temp))
        Path(temp).rename(dest)


if __name__ == "__main__":
    main()
