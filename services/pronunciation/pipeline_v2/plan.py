"""Sentence ownership, reconciliation and hold rules. Never create jobs."""

import re

import arabic
import expansion
from prepare import digest

from .policies import address

LIMIT = {"ko": 256, "pt": 256, "ar": 120, "ja": 135}
# An unquoted terminator followed by more lexical content merits inspection.
# Do not mistake closing punctuation or a reporting clause for a new sentence.
END = re.compile(r"[!?。！？؟]+\s*(?=\w)|(?<!\d)\.\s+(?=[A-ZÀ-Ý가-힣ء-ي])")


def boundaries(lang, left, right):
    if left["book"] != right["book"] or abs(left["page"] - right["page"]) > 1:
        return []
    x, y = left[lang].rstrip(), right[lang].lstrip()
    if not x or not y:
        return []
    if x.endswith(("\u00ad", "-")) and y[0].isalpha():
        return ["possible_split_word"]
    if lang == "pt" and re.search(r"\b(?:Sr|Sra|Dr|Dra|Prof|etc)\.$", x, re.IGNORECASE):
        return ["possible_abbreviation"]
    if x.endswith((",", "،", "，", "、", ";", "؛")) or (
        lang == "pt" and y[0].islower() and x.endswith(".")
    ):
        return ["possible_continuation"]
    return []


def baseline(lang, row, evidence):
    if lang == "ja":
        return None
    if lang == "ar":
        if not evidence:
            return None
        items = arabic.units(evidence)
    else:
        items = expansion.reviewed_spans(row[lang], evidence or {})
    return sum(1 for k, *_ in items if k == "passage")


def prepare(lang, row, adapt, neighbors):
    text = row[lang]
    words, passages, holds, evidence = adapt(row)
    if "\ufffd" in text or any(ord(c) < 32 and c not in "\r\n\t" for c in text):
        holds.append("source_corruption")
    excluded = lang in ("ko", "pt") and evidence and evidence.get("stop") == 0
    if not words and any(c.isalnum() for c in text) and not holds and not excluded:
        holds.append("missing_word_ownership")
    for units in (words, passages):
        end = 0
        for u in units:
            a, b = u["span"]
            if not end <= a < b <= len(text):
                holds.append("invalid_ownership")
            end = b
            if not u["spoken"] and not u["holds"]:
                u["holds"].append("empty_reading")
    for p in passages:
        if len(p["spoken"] or "") > LIMIT[lang]:
            p["holds"].append("long_prompt")
        a, b = p["span"]
        if END.search(text[a:b]):
            p["holds"].append("check_internal_boundary")
        if neighbors:
            p["holds"].append("check_neighbor")
    if any("possible_split_word" in reasons for reasons in neighbors.values()):
        holds.append("possible_split_word")
    if words and not passages:
        holds.append("missing_narration")
    if not words and not passages and not holds:
        holds.append("reviewed_exclusion" if excluded else "silent")
    if lang == "ja":
        before = len(passages) if passages else None
    else:
        before = None if "stale_review" in holds else baseline(lang, row, evidence)
    return {
        "status": "held"
        if holds or any(u["holds"] for u in words + passages)
        else "candidate",
        "location": address(row),
        "source": row["src"],
        "text": text,
        "target_sha": digest(text.encode()),
        "evidence": evidence,
        "holds": holds,
        "neighbors": neighbors,
        "words": words,
        "narration": passages,
        "legacy_passages": before,
    }


def reconcile(lang, rows, adapt):
    seen = set()
    previous = []
    for i, row in enumerate(rows):
        key = address(row)
        if key in seen:
            raise ValueError("Duplicate sentence " + key)
        seen.add(key)
        following = []
        if i + 1 < len(rows):
            nxt = rows[i + 1]
            following = boundaries(lang, row, nxt)
        neighbors = {}
        if previous:
            neighbors[address(rows[i - 1])] = previous
        if following:
            neighbors[address(nxt)] = following
        yield prepare(lang, row, adapt, neighbors)
        previous = following
