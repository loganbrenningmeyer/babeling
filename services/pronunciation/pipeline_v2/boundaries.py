"""Resolve reviewed sentence continuations while retaining row-local reader offsets."""

from copy import deepcopy

from .clauses import plan
from .focused import ja_units
from .limits import REFERENCES, silma_budget
from .policies import unit
from .reconcile_catalog import eligible, reconcile
from .review_catalog import digest, identity


def footnote(row):
    """The exclamation belongs to the prior interjection. Keep the note visible."""
    t = row["text"]
    if not (
        t.startswith("！ ")
        and t.endswith("？[17]」")
        and "[17]" in row["source"]
        and row["holds"] == ["contextual_reading_review"]
    ):
        raise ValueError("Unexpected annotation")
    clean = t.replace("[17]", "")
    words, parts, holds, key = ja_units(row | {"text": clean}, [])
    if holds or len(parts) != 1 or not words:
        raise ValueError("Unresolved reading")
    # Annotation is after the last lexical token. Only a closing quote follows.
    tmp = row | {
        "text": clean,
        "words": words,
        "narration": parts,
        "holds": [],
        "evidence": key,
    }
    reconcile("ja", tmp)
    end = t.index("[17]")
    if tmp["holds"] or any(w["span"][1] > end for w in tmp["words"]):
        raise ValueError("Shifted annotation")
    row.update(
        words=tmp["words"], holds=[], evidence=key, excluded_notes=[[end, end + 4]]
    )
    parts[0]["span"] = [0, len(t)]
    row["narration"] = parts


def segments(lang, row, ends):
    if row["holds"] or len(row["narration"]) != 1:
        raise ValueError(row["location"])
    p = row["narration"][0]
    if (
        set(p["holds"]) - {"check_neighbor", "check_internal_boundary", "long_prompt"}
        or not p["spoken"]
    ):
        raise ValueError("Unexpected hold")
    t = row["text"]
    if p["span"] != [0, len(t)]:
        raise ValueError("Unexpected reader bounds")
    if not ends:
        return [p | {"holds": []}]
    if p["spoken"] != t or p.get("alternate", t) != t:
        raise ValueError("Unaligned split")
    from ja_stage import phonetic

    out = []
    start = 0
    for end in [*ends, len(t)]:
        if not start < end <= len(t) or (end < len(t) and t[end - 1] not in ".。"):
            raise ValueError("Invalid cut")
        raw = t[start:end].lstrip()
        part = unit(end - len(raw), end, raw)
        if lang == "ja":
            part.update(alternate=raw, target=phonetic(raw))
        out.append(part)
        start = end
    if lang == "ja" and "".join(x["target"] for x in out) != p["target"]:
        raise ValueError("Changed phonetics")
    return out


def make_group(lang, members):
    from ja_stage import phonetic

    sep = "" if lang == "ja" else " "
    raw = sep.join(r["text"][slice(*p["span"])] for r, p in members)
    spoken = sep.join(p["spoken"] for _, p in members)
    full = unit(0, len(raw), spoken)
    if lang == "ja":
        full.update(
            target=phonetic(spoken),
            alternate="".join(p["alternate"] for _, p in members),
        )
        if full["target"] != "".join(p["target"] for _, p in members):
            raise ValueError("Join changed reading")
    if lang == "ar":
        pieces, mode = plan({"holds": [], "text": raw}, full)
        if not pieces or any(
            not silma_budget(q["spoken"], v)["fits"] for q in pieces for v in REFERENCES
        ):
            raise ValueError(mode)
    else:
        if not eligible(lang, full):
            raise ValueError("Outside whole take budget")
        pieces = [full]
        mode = "whole"
    if "".join(spoken.split()) != "".join("".join(q["spoken"].split()) for q in pieces):
        raise ValueError("Lost prompt text")
    spans = []
    offset = 0
    for r, p in members:
        a, b = p["span"]
        spans.append(
            {
                "location": r["location"],
                "span": [a, b],
                "group_span": [offset, offset + b - a],
            }
        )
        offset += b - a + len(sep)
    gid = digest([lang, spans, raw, full, pieces])
    group = {
        "id": gid,
        "language": lang,
        "text": raw,
        "members": spans,
        "mode": mode,
        "pieces": pieces,
    }
    for n, ((row, p), ref) in enumerate(zip(members, spans, strict=True)):
        a, b = ref["span"]
        start, stop = ref["group_span"]
        owners = [w for w in row["words"] if a <= w["span"][0] < w["span"][1] <= b]
        if not owners:
            raise ValueError("Orphan segment")
        # Fragment prompts must never be sent independently.
        mapped = full | {
            "span": [a, b],
            "group_id": gid,
            "member": n,
            "group_span": [start, stop],
            "pieces": [],
        }
        for j, q in enumerate(pieces):
            lo, hi = q["span"]
            x, y = max(start, lo), min(stop, hi)
            if x < y:
                mapped["pieces"].append(
                    {
                        "ordinal": j,
                        "span": [a + x - start, a + y - start],
                        "piece_span": [x - lo, y - lo],
                    }
                )
        for w in owners:
            if (
                sum(
                    x["span"][0] <= w["span"][0] < w["span"][1] <= x["span"][1]
                    for x in mapped["pieces"]
                )
                != 1
            ):
                raise ValueError("Word straddles take")
        row["narration"].append(mapped)
    return group


def resolve_pairs(lang, rows, rules):
    changed = {}
    groups = []
    required = set()
    for rule in rules:
        a, b = rule["locations"]
        left, right = rows[a], rows[b]
        if (
            b not in left["neighbors"]
            or a not in right["neighbors"]
            or digest([identity(lang, r) for r in (left, right)]) != rule["bind"]
        ):
            raise ValueError("Stale boundary " + a)
        required.update(k for k in (a, b) if rows[k]["status"] == "held")
        action = rule["action"]
        if action == "hesitation":
            if lang != "pt" or {left["status"], right["status"]} != {"planned", "held"}:
                raise ValueError("Changed outer context")
            continue
        if action not in ("paragraph", "title", "exclude_note", "join"):
            raise ValueError(action)
        if (
            a in changed
            or b in changed
            or left["status"] != "held"
            or right["status"] != "held"
        ):
            raise ValueError("Overlapping approval")
        x, y = deepcopy(left), deepcopy(right)
        if action == "exclude_note":
            footnote(y)
        l = segments(lang, x, rule.get("left_ends", []))
        r = segments(lang, y, rule.get("right_ends", []))
        if action == "title":
            if lang != "pt" or x["text"] != "DR.":
                raise ValueError("Unexpected title")
            l[0]["spoken"] = "Doutor"
            x["words"][0]["spoken"] = "Doutor"
        if action == "exclude_note":
            # Remove the redundant comma before the next row's exclamation.
            for key in ("spoken", "alternate"):
                l[-1][key] = l[-1][key].removesuffix("、")
        x["narration"] = []
        y["narration"] = []
        jobs = [[(x, p)] for p in l[:-1]]
        if action == "paragraph":
            jobs.extend([[(x, l[-1])], [(y, r[0])]])
        else:
            if a.rsplit(":", 1)[0] != b.rsplit(":", 1)[0]:
                raise ValueError("Cross-paragraph join")
            jobs.append([(x, l[-1]), (y, r[0])])
        jobs.extend([[(y, p)] for p in r[1:]])
        for job in jobs:
            groups.append(make_group(lang, job))
        for row in (x, y):
            row.update(status="planned", boundary_action=action)
            changed[row["location"]] = row
    if changed.keys() != required:
        raise ValueError("Incomplete review")
    return changed, groups
