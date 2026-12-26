"""One immutable reader sentence per playback identity. No acoustic segmentation."""

import json
from functools import cache
from collections import Counter
from itertools import groupby
from pathlib import Path

from .boundaries import footnote, segments
from .limits import REFERENCES, qwen_budget, silma_budget
from .reuse import key
from .stage4 import sha, validate
from .stage4h import planner


@cache
def verified():
    rows = json.loads(Path(__file__).with_name("verified_sentences.json").read_text())
    return {(r["lang"], r["location"], r["text_sha"]) for r in rows}


@cache
def split():
    """Halves of one sentence that the published reader map cuts apart."""
    return set(json.loads(Path(__file__).with_name("split_sentences.json").read_text()))


def reader_units(page):
    """Read existing token groups, never infer them from punctuation."""
    words, spaces, sids, pars = (
        page[k] for k in ("words", "spaces", "sentIds", "parIds")
    )
    if not len(words) == len(spaces) == len(sids) == len(pars) or not words:
        raise ValueError("Reader array length mismatch")
    if any(type(i) is not int for ids in (sids, pars) for i in ids):
        raise ValueError("Invalid reader IDs")
    pane = key(words, spaces, sids, pars)
    seen = set()
    for (par, sid), indices in groupby(range(len(words)), lambda i: (pars[i], sids[i])):
        if (par, sid) in seen:
            raise ValueError("Noncontiguous sentence")
        seen.add((par, sid))
        span = list(indices)
        lo, hi = span[0], span[-1] + 1
        text = "".join(words[i] + spaces[i] for i in span).strip()
        digest = key(words[lo:hi], spaces[lo:hi])
        unit = key(
            "reader-unit-v1",
            page["edition"],
            page["build"],
            page["book"],
            page["lang"],
            page["page"],
            pane,
            par,
            sid,
            "sentence",
            lo,
            hi,
            digest,
        )
        raw = "".join(words[i] + spaces[i] for i in span)
        at = -(len(raw) - len(raw.lstrip()))
        tokens = []
        for i in span:
            tokens.append((i, at, at + len(words[i])))
            at += len(words[i]) + len(spaces[i])
        yield (
            f"{page['book']}:{page['page']}:{par}:{sid}",
            {
                "unit_sha": unit,
                "pane_sha": pane,
                "lo": lo,
                "hi": hi,
                "text_sha": digest,
                "text": text,
                # Token positions within this sentence, used to bind words.
                "tokens": tokens,
                "page": page,
                "par": par,
                "sid": sid,
            },
        )


def bind_words(unit, spans):
    """Map sentence-local character spans to reader token ranges.

    A word binds only when the reader tokens covering it add nothing but
    punctuation, and no other word needs the same tokens. Never guess.
    """
    page, text = unit["page"], unit["text"]
    found = {}
    for a, b in set(spans):
        hit = [t for t in unit["tokens"] if t[1] < b and a < t[2]]
        if not hit or hit[0][1] > a or hit[-1][2] < b:
            found[a, b] = None, "outside_reader_tokens"
            continue
        extra = text[hit[0][1] : a] + text[b : hit[-1][2]]
        if any(c.isalnum() for c in extra):
            found[a, b] = None, "inside_longer_reader_word"
            continue
        found[a, b] = (hit[0][0], hit[-1][0] + 1), ""
    shared = Counter(r for r, _ in found.values() if r)
    out = {}
    for span, (tokens, reason) in found.items():
        if tokens and shared[tokens] > 1:
            tokens, reason = None, "shares_reader_word"
        if not tokens:
            out[span] = None, reason
            continue
        lo, hi = tokens
        digest = key(page["words"][lo:hi], page["spaces"][lo:hi])
        uid = key(
            "reader-unit-v1",
            page["edition"],
            page["build"],
            page["book"],
            page["lang"],
            page["page"],
            unit["pane_sha"],
            unit["par"],
            unit["sid"],
            "word",
            lo,
            hi,
            digest,
        )
        out[span] = {
            "unit_sha": uid,
            "pane_sha": unit["pane_sha"],
            "lo": lo,
            "hi": hi,
            "text_sha": digest,
        }, ""
    return out


def local_readings(base, meta, lang):
    """Recover pre-join prompts from 4F, retaining local reviewed readings."""
    g = base.parents[1] / "stage4g" / meta["parent"]
    f = (
        base.parents[1]
        / "stage4f"
        / json.loads((g / "summary.json").read_text())["parent"]
    )
    rules = json.loads(Path(__file__).with_name("boundaries.json").read_text())
    wanted = {
        loc: (rule, i)
        for rule in rules
        if rule["language"] == lang and rule["action"] != "hesitation"
        for i, loc in enumerate(rule["locations"])
    }
    out = {}
    if not wanted:
        return out
    path = f / lang / "catalog/plan.jsonl"
    if (
        sha(path.read_bytes())
        != json.loads((f / "summary.json").read_text())["languages"][lang]["plan_sha"]
    ):
        raise ValueError("Changed pre-join readings")
    for line in path.open():
        r = json.loads(line)
        loc = r["location"]
        if loc not in wanted:
            continue
        rule, i = wanted[loc]
        if rule["action"] == "exclude_note" and i:
            footnote(r)
        units = segments(lang, r, rule.get(("left_ends", "right_ends")[i], []))
        if rule["action"] == "title" and not i:
            units[0]["spoken"] = "Doutor"
        out[loc] = (r["text"], units)
    return out


def combine(row, units, field):
    text = row["text"]
    end = 0
    chunks = []
    for p in units:
        a, b = p["span"]
        if not end <= a < b <= len(text) or not p.get(field) or p.get("group_id"):
            raise ValueError("Invalid sentence components")
        gap = text[end:a]
        if gap.strip():
            raise ValueError("Missing reader content")
        if chunks and gap.isspace():
            chunks.append(gap)
        chunks.append(p[field])
        end = b
    if text[end:].strip():
        raise ValueError("Incomplete reader sentence")
    return "".join(chunks).strip()


def sentence(lang, row, local):
    if row["status"] == "silent":
        return [], "silent"
    if row["location"] in split():
        return [], "split_reader_sentence"
    units = row["narration"]
    if any("group_id" in p for p in units):
        text, units = local[row["location"]]
        if row["text"] != text:
            raise ValueError("Changed group member")
    # Reader sentences are never joined, so a neighbor that looks like it carries
    # the thought on is no reason to hold one. Other neighbor doubts still are.
    flags = {x for found in row.get("neighbors", {}).values() for x in found}
    allowed = {"monitored_whole", "long_prompt"}
    if flags <= {"possible_continuation"}:
        allowed.add("check_neighbor")
    # Sentences read one by one and confirmed whole. A text change revokes it.
    if (lang, row["location"], sha(row["text"].encode())) in verified():
        allowed |= {"check_neighbor", "check_internal_boundary"}
    if (
        row["holds"]
        or not units
        or any(set(p["holds"]) - allowed for p in units)
    ):
        return [], "reading_review"
    validate(row | {"narration": units})
    spoken = combine(row, units, "spoken")
    whole = {"spoken": spoken, "span": [0, len(row["text"])], "holds": [], "pause": 0}
    if lang == "ar":
        parts = []
        # Preserve explicitly reviewed cuts. Otherwise try the entire row first.
        if not any("reviewed_clauses" in p for p in units):
            parts, _ = planner(row, whole)
        if not parts:
            for u in units:
                pieces, reason = planner(row, u)
                if not pieces:
                    return [], reason
                if parts:
                    parts[-1] = parts[-1] | {"pause": 160}
                parts.extend(pieces)
        if "".join(spoken.split()) != "".join(
            "".join(p["spoken"].split()) for p in parts
        ):
            raise ValueError("Arabic text drift")
        if any(
            not silma_budget(p["spoken"], v)["fits"] for p in parts for v in REFERENCES
        ):
            return [], "limit_review"
        for w in row["words"]:
            if (
                sum(
                    p["span"][0] <= w["span"][0] < w["span"][1] <= p["span"][1]
                    for p in parts
                )
                != 1
            ):
                return [], "clause_word_review"
        return parts, "pieces" if len(parts) > 1 else "direct"
    if lang == "ja":
        whole.update(
            alternate=combine(row, units, "alternate"),
            target="".join(p["target"] for p in units),
        )
    if not all(
        qwen_budget(lang, t)["fits"] for t in (spoken, whole.get("alternate")) if t
    ):
        return [], "limit_review"
    return [whole], "direct"
