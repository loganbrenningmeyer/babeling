"""Reconcile generation candidates with frozen source, reviewed edges and unit receipts."""

import json
import re
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from repair_first import prompt

from resolve_holds import boundary, read_csv


def classify(text, lang, left, right, joins):
    """Inspect punctuation on a scratch string only. Never normalize synthesis text."""
    if re.search(r"(?:[A-Z]\.\s*){2,}", text):
        return "initials"
    body = text.rstrip('”’"»)]} “‘«› ')  # noqa: B005
    colon = body.endswith(":") and right.lstrip().startswith(
        ("—", "«", "“", "„", "»", '"', "‘", "–")
    )
    if not colon and not body.endswith((".", "!", "?", "…")):
        return "open_ending"
    parts = []
    reasons = []
    last = 0
    for m in re.finditer(r"(?:\.{2,}|…+|[.!?]+)", body):
        tail = body[m.end() :]
        after = re.match(r'[”’"»“«)\s]*', tail).end()
        following = tail[after:]
        if not following:
            break
        if m.end() + after in joins:
            reasons.append("reviewed_join")
        elif (
            m[0] in ("...", "…")
            and following[:1].islower()
            and not tail[:after].strip()
        ):
            reasons.append("ellipsis_continuation")
        elif (
            m[0] in ("!", "?")
            and re.match(
                r'^[”’"»“«]\s+(?:he|she)\s+(?:said|asked|cried|replied|answered|exclaimed)\b',
                tail,
            )
            and lang == "en"
        ):
            reasons.append("quoted_attribution")
        elif m[0] == "!" and tail.startswith(("—", "–")) and following[1:2].islower():
            reasons.append("dash_aside")
        elif m[0] in ("!", "?") and re.match(r'^[”’"»“«]\s*[,;]', tail):
            reasons.append("quotation_comma")
        elif (
            m[0] == "."
            and re.search(r"\bSt$", body[: m.start()])
            and re.match(r"Clairs\b", following)
            and lang == "de"
        ):
            reasons.append("name_inflection")
        else:
            continue
        parts.append(body[last : m.start()])
        last = m.end()
    inspected = "".join(parts) + body[last:]
    if inspected.endswith(("...", "…")):
        return "trailing_ellipsis"
    speaker = {
        "en": "said|asked|replied|cried|answered|exclaimed",
        "fr": "dit|demanda|répondit|reprit|cria|ajouta|s[’']exclama",
        "de": "fragte|sagte|rief|antwortete|erwiderte|fügte",
        "it": "disse|rispose|domandò|gridò|chiese",
        "es": "dijo|preguntó|contestó|respondió|exclamó",
    }
    if re.search(r'[!?]\s*[”’"»“«]?$', left.rstrip()) and re.match(
        r"^(?:" + speaker[lang] + r")\b", inspected
    ):
        reasons.append("speech_attribution")
        inspected = inspected[:1].upper() + inspected[1:]
    ok, why = boundary(inspected, lang, colon)
    if ok:
        return "pass:" + ("+".join(sorted(set(reasons))) or why)
    return why


def review(audit, report, records, groups, key, q, speeds, receipts, results, write):
    root = q.default
    base = root / "phase-a1"
    final = root / "phase-a5-1/final"
    meta = json.loads((base / "manifest.json").read_text())
    summary = json.loads((final / "summary.json").read_text())
    assert meta["run"] == q.RUN
    verified = root / "split-audit/verified.jsonl"
    assert q.digest(verified.read_bytes()) == meta["pins"]["split-audit/verified.jsonl"]
    for directory, manifest, names in [
        (base, meta, ["overlay.jsonl"]),
        (final, summary, ["edges.jsonl", "decisions.csv"]),
    ]:
        for name in names:
            assert q.digest((directory / name).read_bytes()) == manifest["hashes"][name]

    def index(path):
        with path.open() as f:
            return {tuple(x["location"]): x for x in map(json.loads, f)}

    earlier = index(base / "overlay.jsonl")
    edges = index(final / "edges.jsonl")
    holds = index(root / "phase-a5-2/holds.jsonl")
    actions = defaultdict(lambda: defaultdict(set))
    for x in read_csv(final / "decisions.csv"):
        if x["next"] != "dependent":
            actions[x["book"], int(x["page"]), x["lang"], int(x["par"])][
                int(x["char_offset"])
            ].add(x["next"])
    targets = {
        x["id"]: x
        for x in read_csv(audit / "resolution/decisions.csv")
        if x["route"] in ("source_review", "boundary", "dependent")
    }
    assert len(targets) == 1384
    with verified.open() as f:
        paras = {tuple(x[:4]): x[4:] for x in map(json.loads, f)}
    unit_ids = {
        int(u) for cid in targets for x in groups[cid] for u in x["units"].split()
    }
    with closing(q.readonly(root)) as db:
        units = {
            u: (l, t)
            for u, l, t in db.execute(
                "select id,lang,text from units where kind='passage'"
            )
            if u in unit_ids
        }
    edited = {
        l: o for l, o in index(root / "phase-a5-2/overlay.jsonl").items() if o["edits"]
    }
    last_par = {}
    for book, page, lang, par in paras:
        k = (book, page, lang)
        last_par[k] = max(par, last_par.get(k, 0))
    store = Path.home() / "Library/Application Support/Babeling/Audio First"
    verified_audio = set()
    evidence = []
    for cid, old in targets.items():
        record = records[cid]
        r = report[cid]
        assert (
            r["route"] == old["route"]
            or (old["route"] == "dependent" and r["route"] == "shared")
        ) and r["text"] == old["text"]
        source = old["route"] == "source_review"
        checks = []
        occurrences = []
        for x in groups[cid]:
            book, page, lang, par, i, j = key(x)
            loc = (book, page, lang, par)
            raw, chunks, starts, offsets = paras[loc]
            origin = chunks[0][2]
            a, b = offsets[i - origin], offsets[j - origin]
            sha = q.digest(raw.encode())
            edge = edges.get(loc, {})
            for obj in [edge, earlier.get(loc), holds.get(loc)]:
                if obj:
                    assert obj["source_sha"] == sha
            ids = list(map(int, x["units"].split()))
            pieces = [(u, s, e) for _, u, s, e in chunks if s < j and e > i and u]
            assert [u for u, s, e in pieces] == ids
            for u, s, e in pieces:
                assert units[u] == (
                    lang,
                    prompt(raw[offsets[s - origin] : offsets[e - origin]], lang),
                )
            original = prompt(raw[a:b], lang)
            left = (
                raw[:a].strip()
                or paras.get((book, page, lang, par - 1), [""])[0].strip()
            )
            right = (
                raw[b:].strip()
                or paras.get((book, page, lang, par + 1), [""])[0].strip()
            )
            marks = {n: sorted(v) for n, v in actions[loc].items() if a <= n <= b}
            rec = []
            for u, h in zip(ids, map(int, x["source_jobs"].split()), strict=True):
                unit, voice, state, n, digest = receipts[h]
                assert unit == u and voice == x["voice"]
                if digest and digest not in verified_audio:
                    path = store / digest[:2] / digest[2:4] / (digest + ".flac")
                    assert q.digest(path.read_bytes()) == digest, h
                    verified_audio.add(digest)
                rec.append([h, state, n, digest])
            joins = {
                n - a
                for n, v in marks.items()
                if v == ["join"] and n in edge.get("remove", [])
            }
            if not right and par == last_par[loc[:3]]:
                right = paras.get((book, page + 1, lang, 0), [""])[0].strip()
            patched = raw[a:b]
            if loc in edited:
                changes = sorted(edited[loc]["edits"].values(), reverse=True)
                for start, end, value in changes:
                    if a <= start < end <= b:
                        assert "".join(raw[start:end].split()) == "".join(value.split())
                        patched = patched[: start - a] + value + patched[end - a :]
            repair = (
                original != x["text"]
                and prompt(patched, lang) == x["text"]
                and "edited_text" in r["flags"]
            )
            test = classify(
                x["text"] if repair else original,
                lang,
                left,
                right,
                set() if repair else joins,
            )
            # A.5.1 corrections are relative to the A.1 group starts.
            if not source or repair:
                starts = [g["chars"][0] for g in earlier[loc]["groups"]]
            valid = (set(starts) | set(edge.get("add", [])) | {len(raw)}) - set(
                edge.get("remove", [])
            )
            exact = a in valid and b in valid and not any(a < n < b for n in valid)
            isolated = (
                pieces[0][1] == i and pieces[-1][2] == j and x["shared"] == "False"
            )
            cause = ""
            if original != x["text"] and not repair:
                cause = "spoken_edit"
            elif any(s != "accepted" or n >= 2 or not h for _, s, n, h in rec):
                cause = "receipt"
            elif source and repair and "uncovered_neighbor" in r["flags"]:
                cause = "uncovered_neighbor"
            elif (
                source
                and not repair
                and x["selection"] != "paragraph_hold"
                or source
                and not repair
                and old["reason"] != "hold"
            ):
                cause = old["reason"]
            elif source and not repair and any("hold" in v for v in marks.values()):
                cause = "overlapping_hold"
            elif source and not repair and not isolated:
                cause = "shared_source"
            elif (
                source
                and not repair
                and not any(
                    n < a or n > b for n, v in actions[loc].items() if "hold" in v
                )
            ):
                cause = "unlocated_hold"
            elif (
                source
                and not repair
                and not any(
                    g["tokens"] == [i, j]
                    and g["text"] == original
                    and g["units"] == ids
                    for g in earlier[loc]["groups"]
                )
            ):
                cause = "baseline_mismatch"
            elif not exact:
                cause = "edge_mismatch"
            elif any(
                set(v) - {"split", "keep_boundary", "join", "keep_together"}
                for v in marks.values()
            ):
                cause = "disputed_edge"
            elif not test.startswith("pass:"):
                cause = test
            elif (
                source
                and not repair
                and set(r["flags"].split())
                - {"outside_inventory", "paragraph_hold", "boundary_check"}
            ):
                cause = "additional_flag"
            elif (
                not source
                and old["exact_reader"] != "True"
                and not {a, b}.intersection(edge.get("add", []))
                and not joins
            ):
                cause = "unverified_change"
            if repair and not cause:
                assert set(r["flags"].split()) <= {
                    "edited_text",
                    "neighbor_review",
                    "shared_block",
                    "boundary_check",
                }
                test = "pass:verified_spacing"
            checks.append(cause)
            if source and not repair and not cause:
                occurrences.append(
                    {
                        "location": list(loc),
                        "tokens": [i, j],
                        "units": ids,
                        "source_sha": sha,
                        "atomic_tokens": None,
                        "scope": "isolated_source_review",
                        "block": None,
                        "receipts": rec,
                    }
                )
            evidence.append(
                {
                    "id": cid,
                    "category": old["route"],
                    "book": book,
                    "page": page,
                    "language": lang,
                    "paragraph": par,
                    "start": i,
                    "end": j,
                    "voice": x["voice"],
                    "decision": cause or test,
                    "verified_spacing": repair,
                    "source_sha": sha,
                    "exact_edges": exact,
                    "isolated": isolated,
                    "marks": json.dumps(marks),
                    "paragraph_flags": json.dumps(
                        {n: sorted(v) for n, v in actions[loc].items()}
                    ),
                    "source_jobs": x["source_jobs"],
                    "audio_verified": all(item[-1] in verified_audio for item in rec),
                    "char_start": a,
                    "char_end": b,
                    "paragraph_text": raw.strip(),
                    "left": left[-150:],
                    "original": original,
                    "spoken": x["text"],
                    "right": right[:150],
                }
            )
        results[cid]["reason"] = " | ".join(sorted(set(filter(None, checks)))) or (
            "isolated_source" if occurrences else test
        )
        if any(checks):
            if old["route"] == "dependent":
                r["route"] = "dependent"
            continue
        proposal = dict(
            record, flags=[f for f in record["flags"] if f != "boundary_check"]
        )
        if occurrences:
            assert len(occurrences) == len(groups[cid])
            proposal["occurrences"] = occurrences
        assert len(proposal["occurrences"]) == len(groups[cid])
        q.validate(proposal)
        assert not q.hold(proposal, speeds, True)
        records[cid] = proposal
        r["route"] = "shared" if "shared_block" in proposal["flags"] else "standalone"
    write("context", evidence)
    print("Verified distinct original audio files", len(verified_audio))
