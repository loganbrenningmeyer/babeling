"""Stage 4C. Independently corroborate indexed answers before rebuilding a held row."""

import re
import unicodedata

from .plan import END
from .policies import japanese
from .reconcile_catalog import reconcile
from .review_catalog import digest, identity, review

LETTERS = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        [
            "えー",
            "びー",
            "しー",
            "でぃー",
            "いー",
            "えふ",
            "じー",
            "えいち",
            "あい",
            "じぇい",
            "けー",
            "える",
            "えむ",
            "えぬ",
            "おー",
            "ぴー",
            "きゅー",
            "あーる",
            "えす",
            "てぃー",
            "ゆー",
            "ぶい",
            "だぶりゅー",
            "えっくす",
            "わい",
            "ぜっと",
        ],
        strict=True,
    )
)
COUNTERS = {
    "一歩": "いっぽ",
    "一滴": "ひとしずく",
    "八正道": "はっしょうどう",
    "七三分け": "しちさんわけ",
}


def evidence(text, a, b, v, words):
    from ja_luna import OPTIONS, same
    from ja_stage import phonetic
    from japanese import kana

    w = text[a:b]
    if not (0 <= a < b <= len(text) and re.fullmatch("[ぁ-ゖ][ぁ-ゖー]*", v)) or (
        v.endswith("っ") and w not in ("通っ", "行っ")
    ):
        return False
    if a == 0 and text in (w, w + ".") and re.fullmatch("X{0,3}(IX|IV|V?I{0,3})", w):
        n = (
            10 * w.count("X")
            + 5 * w.count("V")
            + w.count("I")
            - 2 * int(w.endswith(("IV", "IX")))
        )
        return phonetic(v) == phonetic(str(n))
    letter = unicodedata.normalize("NFKC", w)
    if letter in LETTERS:
        return (
            not re.search(
                "[a-zA-ZＡ-Ｚａ-ｚ]", text[max(0, a - 1) : a] + text[b : b + 1]
            )
            and v == LETTERS[letter]
        )
    if re.fullmatch("[ァ-ヶー・]+", w):
        return kana(w.replace("・", "")) == v
    spans = [x for x in words if x[0] < b and a < x[1]]
    if (
        not spans
        or spans[0][0] != a
        or spans[-1][1] != b
        or "".join(x[2] for x in spans) != w
    ):
        return False
    if len(spans) > 1 and (
        len(spans) != 2 or not re.fullmatch("[一二三四五六七八九十百千]+", spans[0][2])
    ):
        return False
    return (
        v == COUNTERS.get(w)
        or v in OPTIONS.get(w, "").split()
        or same(v) == same(phonetic(w))
        or (len(spans) == 2 and phonetic(v) == phonetic(w))
        or (len(spans) == 1 and same(spans[0][3]) == same(v))
    )


def retry_japanese(row, draft, items, *, verify=evidence):
    from ja_fragments import playback_words
    from ja_luna import targets
    from ja_stage import resolve
    from japanese import kana

    t = row["text"]
    if not items or not draft or draft["ja"] != t or draft["source"] != row["source"]:
        return None
    marked = {(i, w) for i, w in draft["holds"] if t.startswith(w, i)}
    invalid = False
    for i, w in draft["holds"]:
        if (i, w) in marked or w == "manual passage review":
            continue
        if not w.startswith(("invalid Luna", "pending Luna")):
            return None
        invalid = True
    required = {i: i + len(w) for i, w in marked}
    if invalid:
        for i in targets(draft | {"holds": list(marked)}):
            required.setdefault(i, i + 1)
    edits = {i: (w, v) for i, w, v in draft.get("luna", {}).get("changes", [])}
    end = 0
    for a, b, value in sorted(items):
        v = kana(value)
        if (
            a < end
            or b < required.get(a, a + 1)
            or not verify(t, a, b, v, draft["words"])
        ):
            return None
        edits[a] = (t[a:b], v)
        required.pop(a, None)
        end = b
    if required:
        return None
    try:
        fixed = resolve(
            {k: draft[k] for k in ("book", "page", "par", "sent", "ja", "source")},
            overrides=edits,
        )
    except ValueError:
        return None
    if (
        fixed["holds"]
        or not fixed["full"]
        or re.search("[a-zA-ZＡ-Ｚａ-ｚ]", fixed["katakana"])
    ):
        return None

    # Preserve all independent readings outside the approved spans.
    def untouched(words):
        return [x for x in words if not any(a < x[1] and x[0] < b for a, b, _ in items)]

    if untouched(fixed["words"]) != untouched(draft["words"]):
        return None
    fixed.update(audio_words=playback_words(fixed), key=draft["key"])
    words, parts, holds, key = japanese({"ja": t, "src": row["source"]}, fixed)
    if holds or not words or len(parts) != 1 or parts[0]["holds"]:
        return None
    p = parts[0]
    if END.search(t):
        p["holds"].append("check_internal_boundary")
    if row["neighbors"]:
        p["holds"].append("check_neighbor")
    result = row | {"words": words, "narration": parts, "holds": [], "evidence": key}
    reconcile("ja", result)
    return result if not result["holds"] else None


def retry(lang, row, draft, decisions, neighbors):
    data = decisions["retry"]
    changes = []
    if lang == "ja" and row["holds"] == ["contextual_reading_review"]:
        repaired = retry_japanese(
            row, draft, data["ja"].get(digest(identity(lang, row)))
        )
        if not repaired:
            return []
        row.update(repaired)
        changes.append("indexed_reading")
    if row["holds"] or not any(
        set(p["holds"]) & {"check_neighbor", "check_internal_boundary"}
        for p in row["narration"]
    ):
        return changes
    labels = decisions["internal"] | data["internal"]
    changes.extend(
        review(
            lang, row, None, {"internal": labels, "points": data["internal"]}, neighbors
        )
    )
    return changes
