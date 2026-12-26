"""Offline Stage 4B decisions. No model-generated sentence text enters the ledger."""

import hashlib
import json
import re

from .plan import END
from .policies import japanese
from .reconcile_catalog import eligible, reconcile, split


def digest(identity):
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()


def identity(lang, row):
    return [lang, row["location"], row["text"], row["source"]]


def japanese_repair(row, draft, reading):
    from ja_fragments import playback_words
    from ja_luna import OPTIONS, same
    from ja_stage import phonetic, resolve
    from japanese import kana

    if (
        not draft
        or not reading
        or draft["ja"] != row["text"]
        or draft["source"] != row["source"]
    ):
        return None
    text = row["text"]
    marked = sorted({(i, w) for i, w in draft["holds"] if text[i : i + len(w)] == w})
    suggestions = reading.split("|")
    if not marked or len(marked) != len(suggestions):
        return None
    previous = {a: (w, r) for a, b, w, r in draft["words"]}
    context = {
        a: (w, new) for a, w, old, new in draft.get("luna", {}).get("conflicts", [])
    }
    edits = {a: (w, r) for a, w, r in draft.get("luna", {}).get("changes", [])}
    group = {}
    for (i, w), v in zip(marked, suggestions, strict=True):
        if not re.fullmatch("[ぁ-ゖ][ぁ-ゖー]*", v) or len(v) > 6 * len(w) + 2:
            return None
        old = previous.get(i)
        if old and old[0] != w:
            return None
        if re.fullmatch("[ァ-ヶー・]+", w):
            if kana(w.replace("・", "")) != v:
                return None
        elif not old:
            return None
        elif v.endswith("っ") and re.fullmatch("[一二三四五六七八九十百千]+", w):
            j = i + len(w)
            if j not in previous:
                return None
            follow = previous[j][0]
            combined = phonetic(w + follow)
            if not combined.startswith(v) or len(combined) <= len(v):
                return None
            group[i] = (w + follow, combined)
        elif not (
            same(old[1]) == same(v)
            or context.get(i) == (w, v)
            or v in OPTIONS.get(w, "").split()
            or same(phonetic(w)) == same(v)
        ):
            return None
        edits[i] = (w, v)
    try:
        fixed = resolve(
            {k: draft[k] for k in ("book", "page", "par", "sent", "ja", "source")},
            overrides=edits,
        )
    except ValueError:
        return None
    if fixed["holds"] or not fixed["full"] or re.search("[A-Za-z]", fixed["katakana"]):
        return None
    words = playback_words(fixed)
    for a, (w, r) in group.items():
        b = a + len(w)
        children = [x for x in words if x[0] < b and a < x[1]]
        if (
            len(children) != 2
            or children[0][0] != a
            or children[-1][1] != b
            or r not in fixed["full"]
        ):
            return None
        words = sorted([x for x in words if x not in children] + [[a, b, w, r]])
    fixed.update(audio_words=words, key=draft["key"])
    words, parts, holds, evidence = japanese({"ja": text, "src": row["source"]}, fixed)
    if holds or not words or len(parts) != 1 or parts[0]["holds"]:
        return None
    if END.search(text):
        parts[0]["holds"].append("check_internal_boundary")
    if row["neighbors"]:
        parts[0]["holds"].append("check_neighbor")
    updated = row | {
        "words": words,
        "narration": parts,
        "holds": [],
        "evidence": evidence,
    }
    reconcile("ja", updated)
    if updated["holds"]:
        return None
    return updated


def review(lang, row, draft, decisions, neighbors):
    changes = []
    idn = identity(lang, row)
    if lang == "ja" and row["holds"] == ["contextual_reading_review"]:
        fixed = japanese_repair(row, draft, decisions["ja"].get(digest(idn)))
        if fixed:
            row.update(fixed)
            changes.append("verified_context")
    if row["holds"]:
        return changes
    links = row["neighbors"]
    independent = bool(links) and all(
        neighbors.get((row["location"], other)) == "P"
        and set(reasons) == {"possible_continuation"}
        for other, reasons in links.items()
    )
    out = []
    for p in row["narration"]:
        if independent and "check_neighbor" in p["holds"]:
            p["holds"].remove("check_neighbor")
            changes.append("natural_pause")
        parts = None
        if set(p["holds"]) - {"long_prompt"} == {"check_internal_boundary"}:
            labels = decisions["internal"].get(digest(idn + [p["span"]]))
            if labels and re.fullmatch("[SK]+", labels):
                parts = split(
                    lang,
                    row,
                    p,
                    labels,
                    indexed=digest(idn + [p["span"]]) in decisions.get("points", {}),
                )
                if parts:
                    changes.append("context_boundary")
        for q in parts or [p]:
            if lang != "ar" and not q["holds"] and not eligible(lang, q):
                q["holds"].append("monitored_whole")
            out.append(q)
    row["narration"] = out
    return changes


def edge_index(lang, path, decisions):
    index = {}
    prev = None
    with path.open() as f:
        for line in f:
            r = json.loads(line)
            if prev and r["location"] in prev["neighbors"]:
                a, b = prev["location"], r["location"]
                token = digest(
                    [lang, a, b, prev["text"], r["text"], prev["source"], r["source"]]
                )
                decision = decisions["edge"].get(token)
                index[a, b] = index[b, a] = decision
            prev = r
    return index
