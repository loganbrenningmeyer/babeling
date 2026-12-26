"""4E. Context votes are tied to their inputs and never substitute generated prose."""

import json
import re
from collections import deque

from .context_catalog import replacement, restore
from .plan import END
from .reconcile_catalog import eligible, split
from .review_catalog import digest, identity


def damaged(lang, row):
    known = replacement(lang, row)
    if known:
        return known
    text = row["text"]
    if any(c in row["source"] for c in "{}") or "{" in text or "}" not in text:
        return None
    clean = text.partition("}")[0].rstrip()
    if clean.endswith(("」", "”", "».")):
        return clean
    return None


def edge_votes(lang, path, decisions):
    votes = {}
    window = deque([None], maxlen=4)

    def scope(prev, row, nxt):
        loc = row["location"]
        expected = decisions["assessment"]["scope"].get(lang + "|" + loc)
        if not expected:
            return

        def text(other):
            return (
                other["text"]
                if other and other["location"].split(":")[0] == loc.split(":")[0]
                else ""
            )

        if digest(identity(lang, row) + [text(prev)[-55:], text(nxt)[:55]]) == expected:
            votes[loc, None] = "matched"

    def inspect():
        prev, left, right, nxt = window
        scope(prev, left, right)
        if nxt is None:
            scope(left, right, None)
        a, b = left["location"], right["location"]
        if b not in left["neighbors"] or a not in right["neighbors"]:
            return

        def excerpt(r):
            return (
                r["text"]
                if r and r["location"].split(":")[0] == a.split(":")[0]
                else ""
            )

        pair = [
            lang,
            a,
            b,
            left["text"],
            right["text"],
            left["source"],
            right["source"],
        ]
        token = digest(pair + [excerpt(prev)[-55:], excerpt(nxt)[:55]])
        vote = decisions["assessment"]["edge"].get(token)
        earlier = decisions["retry"]["edge"].get(digest(pair))
        if (
            vote == earlier == "P"
            and not damaged(lang, left)
            and not damaged(lang, right)
        ):
            votes[a, b] = votes[b, a] = "P"

    with path.open() as stream:
        for line in stream:
            window.append(json.loads(line))
            if len(window) == 4:
                inspect()
        if len(window) >= 3:
            window.append(None)
            inspect()
    return votes


def reading(row, draft, decisions):
    from ja_stage import phonetic
    from japanese import kana

    key = digest(identity("ja", row))
    spans = decisions["assessment"]["word"].get(key)
    if not spans:
        return None
    t = row["text"]
    if re.search(r"\[\d+\]|[0-9]—|[0-9][-・][0-9]|(?:^|[^一二三四五六七八九])一八—", t):
        return None
    extra = set()
    for a, b, value in spans:
        v = kana(value)
        w = t[a:b]
        if not re.fullmatch("[ぁ-ゖ][ぁ-ゖー]*", v) or v.endswith("っ"):
            continue
        if re.fullmatch("[0-9]+", w) and t[b:].startswith(
            ("丁目", "匹", "分", "本", "歳", "日", "時", "年", "章", "歩")
        ):
            return None
        if (
            re.fullmatch(
                "[一二三四五六七八九十百千万億0-9]+(?:組|箱|晩|週間|世紀|頭|服|番目|ダース|か所|等|幅)?",
                w,
            )
            and phonetic(w) == phonetic(v)
            and not t[b:].startswith(
                ("丁目", "匹", "分", "本", "歳", "日", "時", "年", "章", "歩")
            )
        ):
            extra.add((a, b, v))
        if (w, v) in {
            ("一悶着", "ひともんちゃく"),
            ("一振り", "ひとふり"),
            ("一世紀", "いっせいき"),
            ("塩水", "しおみず"),
        }:
            extra.add((a, b, v))
        if (
            w in ("e", "r")
            and v in ("いー", "あーる")
            and t[b:].startswith(("』", "の字"))
            and v == {"e": "いー", "r": "あーる"}[w]
        ):
            extra.add((a, b, v))
    return restore(row, draft, {key: spans}, additional=extra, allow_lexical=True)


def assess(lang, row, draft, decisions, links):
    clean = damaged(lang, row)
    if clean:
        if row["holds"] == ["source_corruption"]:
            return []
        # A lone closing brace is an editorial repair. Text after it can be audible.
        if row["text"].partition("}")[2].strip():
            row["holds"] = ["source_corruption"]
            return ["quarantine_suffix"]
        return ["editorial_brace"]
    if not links.get((row["location"], None)) and not row["neighbors"]:
        return []
    changes = []
    if (
        links.get((row["location"], None))
        and lang == "ja"
        and row["holds"] == ["contextual_reading_review"]
    ):
        fixed = reading(row, draft, decisions)
        if not fixed:
            return []
        row.update(fixed)
        changes.append("assessed_reading")
    if row["holds"]:
        return changes
    independent = bool(row["neighbors"]) and all(
        links.get((row["location"], other)) == "P"
        and reasons == ["possible_continuation"]
        for other, reasons in row["neighbors"].items()
    )
    data = decisions["assessment"]
    result = []
    for p in row["narration"]:
        if independent and "check_neighbor" in p["holds"]:
            p["holds"].remove("check_neighbor")
            changes.append("assessed_pause")
        parts = None
        if (
            links.get((row["location"], None))
            and "check_internal_boundary" in p["holds"]
        ):
            key = identity(lang, row) + [p["span"]]
            matches = list(END.finditer(row["text"][slice(*p["span"])]))
            labels = "".join(
                data["boundary"].get(digest(key + [m.start()]), "?") for m in matches
            )
            prior = decisions["retry"]["internal"].get(digest(key))
            if (
                labels
                and len(labels) == len(matches)
                and re.fullmatch("[SK]+", labels)
                and (not prior or prior == labels)
            ):
                parts = split(
                    lang,
                    row,
                    p,
                    labels,
                    indexed=True,
                    approved_targets=data["kana"],
                    target_key=key,
                )
                if parts:
                    changes.append("assessed_boundary")
        for q in parts or [p]:
            if lang != "ar" and not q["holds"] and not eligible(lang, q):
                q["holds"].append("monitored_whole")
            result.append(q)
    row["narration"] = result
    return changes
