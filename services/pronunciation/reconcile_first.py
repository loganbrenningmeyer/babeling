"""Offline Audio First A.1. Produce occurrence overlays, never fleet inputs."""

import argparse
import csv
import io
import itertools
import json
import re
import tempfile
import unicodedata
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

from repair_first import (
    GERMAN,
    PINS,
    RUN,
    WORD,
    clean,
    default,
    digest,
    location,
    prompt,
    require,
    snapshot,
)

# Synthesis boundaries internal to a verified reader slot. These are evidence of
# chunking, never evidence that the reader's sentence IDs are linguistically right.
CUTS = {
    "mid_sentence",
    "short_tail",
    "clause_cut",
    "inside_word",
    "detached_punctuation",
    "dropped_punctuation",
}
SILENT = "sentence_isolated punctuation"


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def edits_for(row, raw, lang, units):
    """Allow only pinned, literal transformations. Coordinates are in the source."""
    i = int(row["char_offset"])
    issue = row["issue"]
    text = row["detail"]
    if issue == "spaced_word" and raw.startswith(text, i):
        if lang in ("fr", "it") and re.fullmatch(r"[LlNn]\s*['’]\s*[^\W\d_]+", text):
            return i, i + len(text), "".join(text.split())
        if (
            lang == "fr"
            and text in ("M me", "M lle")
            and (
                raw[i + len(text) :].lstrip()[:1].isupper()
                or raw[i + len(text) :].startswith((" de Sinclèves", " d'Androl"))
            )
        ):
            return i, i + len(text), text.replace(" ", "")
        if lang == "de" and raw.startswith("D ie Henrietta", i):
            return i, i + 4, "Die"
    if (
        issue == "missing_space"
        and raw.startswith(text, i)
        and re.fullmatch(r"[a-zà-ÿ],[A-Za-zÀ-ÿ]", text)
    ):
        # Detector offsets are relative to stripped prompts. Verify before applying.
        return i + 2, i + 2, " "
    if issue in ("soft_hyphen", "combining_accent"):
        match = re.match(
            r"\w+\xad\w+" if issue == "soft_hyphen" else r"\w+\u0300", raw[i:]
        )
        if match and unicodedata.normalize("NFC", match[0].replace("\xad", "")) == text:
            return i, i + len(match[0]), text
    if issue == "foreign_debris" and int(row["left_unit"]) in GERMAN:
        uid = int(row["left_unit"])
        source = units[uid][2]
        fixed = clean(uid, source, issue)
        if fixed and raw.startswith(source, i):
            return i + len(fixed), i + len(source), ""
    return None


def rewrite(raw, changes):
    """Create a reversible char map. Each output char points to its original interval."""
    result = []
    owners = []
    cursor = 0
    for a, b, replacement in sorted(changes):
        require(cursor <= a <= b <= len(raw), "Conflicting edits")
        result.append(raw[cursor:a] + replacement)
        owners.extend((k, k + 1) for k in range(cursor, a))
        owners.extend([(a, b)] * len(replacement))
        cursor = b
    result.append(raw[cursor:])
    owners.extend((k, k + 1) for k in range(cursor, len(raw)))
    return "".join(result), owners


def boundaries(raw, sents, flags):
    edges = set(sents)
    merged = set()
    for fid, r in flags:
        i = int(r["char_offset"])
        if (
            r["issue"] == "sentence_abbreviated title"
            and r["lang"] == "en"
            and i in edges
            and re.search(r"\bMr\.\s*$", raw[:i])
            and re.match(r"Fogg\b", raw[i:])
        ):
            edges.remove(i)
            merged.add(fid)
    return sorted(edges), merged


def reconcile(loc, raw, cs, sents, offsets, flags, units, lookup, blocked):
    lang = loc[2]
    base = cs[0][2]

    def token(i):
        return base + bisect_right(offsets, i) - 1

    edges, merged = boundaries(raw, sents, flags)
    # The five audited Henrietta passages have the article in a separate slot.
    for fid, r in flags:
        i = int(r["char_offset"])
        if (
            r["issue"] == "ship_article"
            and loc[:2] == ("tour-du-monde", 253)
            and i in edges
            and re.search(r"(?:\bThe |\bLa |\bD |\bL[’ ]|\bL’ )$", raw[:i])
            and re.match(r"(?:ie |' )?Henrietta\b", raw[i:])
        ):
            edges.remove(i)
            merged.add(fid)
    changes = {}
    holds = []
    for fid, r in flags:
        edit = edits_for(r, raw, lang, units)
        if edit:
            changes[fid] = edit
        elif fid not in merged and r["issue"] not in CUTS | {SILENT}:
            holds.append(fid)
    fixed, owners = rewrite(raw, changes.values())
    words = []
    for m in WORD.finditer(fixed):
        a, b = owners[m.start()][0], owners[m.end() - 1][1]
        w = prompt(m[0], lang)
        words.append(
            {
                "text": w,
                "chars": [a, b],
                "tokens": [token(a), token(b - 1) + 1],
                "unit": lookup.get((lang, "word", w)),
            }
        )
    spans = [(i, offsets[hi - base], u) for i, u, lo, hi in cs if u]
    groups = []
    for a, b in zip(edges, edges[1:] + [len(raw)]):
        require(a in offsets and b in offsets, "Slot inside token")
        affected = [(i, j, u) for i, j, u in spans if i < b and j > a]
        ids = [u for i, j, u in affected]
        split = len(ids) > 1
        silent = not WORD.search(raw[a:b]) and not any(c.isalnum() for c in raw[a:b])
        local = [(x - a, y - a, t) for x, y, t in changes.values() if a <= x and y <= b]
        crossing = any(x < a < y or x < b < y for x, y, _ in changes.values()) or any(
            x < a < y or x < b < y for x, y in (w["chars"] for w in words)
        )
        text = prompt(rewrite(raw[a:b], local)[0], lang)
        targets = [w["text"] for w in words if a <= w["chars"][0] < b]
        reasons = []
        if crossing or WORD.findall(text) != targets:
            reasons.append("cross_slot_edit_or_word")
        if holds:
            reasons.append("unresolved_paragraph_flags")
        if any(u in blocked for u in ids):
            reasons.append("receipt_exception")
        if any(i < a or j > b for i, j, u in affected):
            reasons.append("shared_with_neighbor")
        if not targets:
            reasons.append("no_spoken_words")
        dropped = any(
            r["issue"] == "dropped_punctuation" and a <= int(r["char_offset"]) < b
            for _, r in flags
        )
        if silent and not crossing:
            action = "skip_silent"
        elif split or local or dropped:
            if reasons:
                action = "review"
            elif lookup.get((lang, "passage", text)):
                action = "check_reuse"
            elif len(text) > 260:
                action = "long_form_pilot"
            else:
                action = "single_take"
        else:
            action = "retain"
        groups.append(
            {
                "tokens": [token(a), token(b)],
                "chars": [a, b],
                "units": ids,
                "split": split,
                "text": text,
                "action": action,
                "reasons": reasons,
                "existing": lookup.get((lang, "passage", text)),
            }
        )
    # Treat all slots sharing the same physical cut as one atomic replacement.
    # A tail followed by a new sentence in one FLAC cannot be dropped on its own.
    physical = {i for i, *_ in cs}
    blocks = []
    for g in groups:
        if not blocks or g["chars"][0] in physical:
            blocks.append([])
        blocks[-1].append(g)
    for block in blocks:
        if not any(
            g["action"] == "review" and "shared_with_neighbor" in g["reasons"]
            for g in block
        ):
            continue
        spoken = [g for g in block if g["action"] != "skip_silent"]
        if any(set(g["reasons"]) - {"shared_with_neighbor"} for g in spoken):
            continue
        for g in spoken:
            g["atomic_tokens"] = [block[0]["tokens"][0], block[-1]["tokens"][1]]
            if g["action"] == "retain":
                g["action"] = "preserve_neighbor"
                continue
            g["action"] = (
                "check_reuse"
                if g["existing"]
                else ("long_form_pilot" if len(g["text"]) > 260 else "single_take")
            )
            g["reasons"] = []
    for group in groups:
        if group["action"] in ("single_take", "long_form_pilot"):
            require(
                not group["reasons"] and group["text"] and not group["existing"],
                "Unsafe candidate",
            )
            a, b = group["chars"]
            require(
                not any(a < edge < b for edge in edges),
                "Candidate spans sentence slots",
            )
            require(
                WORD.findall(group["text"])
                == [w["text"] for w in words if a <= w["chars"][0] < b],
                "Candidate lost a word",
            )
    require(
        [w["text"] for w in words]
        == [prompt(word, lang) for word in WORD.findall(fixed)],
        "Word coverage mismatch",
    )
    require(
        "".join(raw[a:b] for a, b in (g["chars"] for g in groups)) == raw,
        "Source coverage mismatch",
    )
    return {
        "location": loc,
        "source_sha": digest(raw.encode()),
        "findings": [f for f, _ in flags],
        "edits": changes,
        "merged": sorted(merged),
        "holds": holds,
        "groups": groups,
        "words": words,
    }


def build(root, out):
    files = {name: (root / name).read_bytes() for name in PINS}
    for name, data in files.items():
        require(digest(data) == PINS[name], name)
    stamp, spans, units, jobs, voices, _word_ids = snapshot(root)
    lookup = {v: k for k, v in units.items()}
    flags = list(
        csv.DictReader(io.StringIO(files["split-audit/boundaries.csv"].decode()))
    )
    byloc = defaultdict(list)
    for i, r in enumerate(flags, 1):
        byloc[location(r)].append((i, r))
    blocked = {
        u
        for u, rows in jobs.items()
        if any(
            st in ("quarantine", "excluded", "held")
            or (st == "accepted" and attempt >= 2)
            for _, _, st, attempt, _ in rows
        )
    }
    counts = Counter()
    actions = Counter()
    candidates = {}
    decisions = {}
    gaps = defaultdict(list)
    with (out / "overlay.jsonl").open("w") as stream:
        for line in files["split-audit/verified.jsonl"].splitlines():
            b, n, l, k, t, cs, s, o = json.loads(line)
            loc = (b, n, l, k)
            require(
                o[0] == 0
                and o[-1] == len(t)
                and all(a < b for a, b in itertools.pairwise(o)),
                "Offsets",
            )
            base = cs[0][2]
            for i, u, lo, hi in cs:
                require(o[lo - base] == i, "Token drift")
                txt = prompt(t[i : o[hi - base]], l)
                if u:
                    require(
                        spans.pop((b, n, l, lo)) == (hi, u)
                        and units[u] == (l, "passage", txt),
                        "Queue drift",
                    )
                else:
                    require(not WORD.search(txt), "Unexpected silent text")
            rows = byloc.pop(loc, [])
            if not rows:
                continue
            plan = reconcile(loc, t, cs, s, o, rows, units, lookup, blocked)
            print(encode(plan), file=stream)
            for w in plan["words"]:
                if not w["unit"] and not w["text"].isdigit():
                    gaps[l, w["text"]].append([*loc, *w["tokens"]])
            for fid, r in rows:
                i = int(r["char_offset"])
                if fid in plan["edits"]:
                    status = "spoken_edit"
                elif fid in plan["merged"]:
                    status = (
                        "merge_title"
                        if r["issue"] == "sentence_abbreviated title"
                        else "merge_article"
                    )
                elif r["issue"] == SILENT and any(
                    g["action"] == "skip_silent" and i in g["chars"]
                    for g in plan["groups"]
                ):
                    status = "skip_silent"
                elif r["issue"] in CUTS and any(
                    g["chars"][0] <= i < g["chars"][1]
                    and g["action"] in ("long_form_pilot", "single_take", "check_reuse")
                    for g in plan["groups"]
                ):
                    status = "whole_slot_candidate"
                else:
                    status = "review"
                decisions[fid] = status
                counts[status] += 1
            for g in plan["groups"]:
                if g["split"]:
                    actions[g["action"]] += 1
                if g["action"] not in ("single_take", "long_form_pilot"):
                    continue
                for voice in sorted(voices[l]):
                    key = digest(encode([RUN, l, voice, g["text"]]).encode())
                    entry = candidates.setdefault(
                        key,
                        {
                            "id": key,
                            "voice": voice,
                            "lang": l,
                            "text": g["text"],
                            "action": g["action"],
                            "allow_split": False,
                            "status": "offline_candidate",
                            "requires": [
                                "reconcile_receipts",
                                "verify_sentence",
                                "protect_neighbors",
                                "check_complete_take",
                            ],
                            "occurrences": [],
                        },
                    )
                    entry["occurrences"].append([*loc, *g["tokens"], g["units"]])
    require(
        not spans and not byloc and len(decisions) == len(flags), "Incomplete coverage"
    )
    with (out / "receipt_exceptions.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["unit", "job", "voice", "state", "attempt", "master", "reason"]
        )
        for u in sorted(blocked):
            for job, voice, state, attempt, sha in jobs[u]:
                if state in ("quarantine", "held", "excluded") or (
                    state == "accepted" and attempt >= 2
                ):
                    writer.writerow(
                        [
                            u,
                            job,
                            voice,
                            state,
                            attempt,
                            sha,
                            "possible_retry_join" if state == "accepted" else state,
                        ]
                    )
    with (out / "findings.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["finding", "disposition", *flags[0]])
        for i, row in enumerate(flags, 1):
            writer.writerow([i, decisions[i], *row.values()])
    with (out / "word_gaps.jsonl").open("w") as f:
        for (l, w), refs in sorted(gaps.items()):
            alternate = w.replace("’", "'") if "’" in w else w.replace("'", "’")
            print(
                encode(
                    {
                        "lang": l,
                        "text": w,
                        "occurrences": refs,
                        "alternate": lookup.get((l, "word", alternate)),
                    }
                ),
                file=f,
            )
    for action in ("single_take", "long_form_pilot"):
        with (out / (action + ".jsonl")).open("w") as f:
            for entry in candidates.values():
                if entry["action"] == action:
                    print(encode(entry), file=f)
    info = {
        "run": RUN,
        "planner": digest(Path(__file__).read_bytes()),
        "snapshot": stamp,
        "pins": PINS,
        "findings": counts,
        "split_groups": actions,
        "hashes": {p.name: digest(p.read_bytes()) for p in out.iterdir()},
    }
    (out / "manifest.json").write_text(json.dumps(info, indent=2))
    print(counts, actions)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    dest = cli.parse_args().destination.resolve()
    if dest.exists():
        cli.error("Use a fresh directory")
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        build(default, Path(folder))
        Path(folder).rename(dest)
