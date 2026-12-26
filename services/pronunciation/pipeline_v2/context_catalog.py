"""Stage 4D. Rebuild unresolved Japanese spans from independently checkable context."""

import re
import unicodedata

from .retry_catalog import LETTERS, evidence, retry, retry_japanese
from .review_catalog import digest, identity

REPAIRS = {
    (
        "ar",
        "pinocchio:217:4:17",
        "299fc28fadadbc32a12af6fabfc4b834f30fdc1244879d46676b8b3843641640",
    ): ("بافترا��ي", "بافترائه"),
    (
        "ja",
        "jekyll-and-hyde:8:0:7",
        "b91913c090bb2f732eec1ffe0b42c7f7c52d08c86894dfe6a4f1b5f70c430bed",
    ): ("小切手は本物だった。」", "小切手は本物だった。」"),
}


def replacement(lang, row):
    rule = REPAIRS.get((lang, row["location"], row["target_sha"]))
    if not rule or row["text"].count(rule[0]) != 1:
        return None
    return rule[1] if lang == "ja" else row["text"].replace(*rule)


def heading(row):
    from ja_stage import phonetic

    if not row["location"].endswith(":0:0"):
        return None
    m = re.match(r"^(?:第)?(X{0,3}(?:IX|IV|V?I{0,3}))(?=[.．。章]|$)", row["text"])
    if (
        not m
        or not m[1]
        or not re.match(r"^(?:CHAPTER )?" + m[1] + r"(?=\.|\s|$)", row["source"])
    ):
        return None
    w = m[1]
    n = (
        10 * w.count("X")
        + 5 * w.count("V")
        + w.count("I")
        - 2 * int(w.endswith(("IV", "IX")))
    )
    return [m.start(1), m.end(1), phonetic(str(n))]


def contextual(t, a, b, v):
    from ja_stage import phonetic
    from japanese import kana

    w = t[a:b]
    if re.fullmatch("[ァ-ヶー・]+", w) and "・" in w:
        return kana(w.replace("・", ""))
    if (
        w == "方"
        and v == "がた"
        and t[:a].endswith(("あなた", "婦人", "旦那", "紳士", "先生"))
    ):
        return v
    if w == "麻布" and v == "あさぬの" and t[b:].startswith("のテーブル"):
        return v
    if re.fullmatch("[1-9][0-9]{0,2}", w) and re.fullmatch("[ぁ-ゖー]+", v):
        if t[:a].endswith(("[", "［", "-", "—", "・")) or t[b:].startswith(
            ("—", "-", "・", "丁目", "歳", "分", "本", "匹", "年", "万", "日", "時")
        ):
            return None
        if phonetic(v) == phonetic(w):
            return v
    if re.fullmatch("[A-Za-zＡ-Ｚａ-ｚ]", w):
        if re.search("[a-zA-ZＡ-Ｚａ-ｚ]", t[max(0, a - 1) : a] + t[b : b + 1]):
            return None
        if w.islower() and "—" not in t:
            return None
        return LETTERS[unicodedata.normalize("NFKC", w).upper()]
    return None


def restore(row, draft, data, *, additional=(), allow_lexical=False):
    from japanese import kana

    t = row["text"]
    if not draft or draft["ja"] != t or draft["source"] != row["source"]:
        return None
    title = heading(row)
    items = {}
    for a, b, value in data.get(digest(identity("ja", row)), []):
        items[a] = (b, kana(value))
    if title:
        items[title[0]] = (title[1], title[2])
    for m in re.finditer("[A-Za-zＡ-Ｚａ-ｚ]", t):
        if title and title[0] <= m.start() < title[1]:
            continue
        items.setdefault(m.start(), (m.end(), ""))
    confirmed = set(additional)
    updates = []
    for a, (b, v) in sorted(items.items()):
        if title and a == title[0]:
            reading = title[2]
        else:
            reading = contextual(t, a, b, v)
        if reading:
            confirmed.add((a, b, reading))
        updates.append([a, b, reading or v])
    if not confirmed and not allow_lexical:
        return None

    def verify(text, a, b, value, words):
        return (a, b, value) in confirmed or evidence(text, a, b, value, words)

    return retry_japanese(row, draft, updates, verify=verify)


def improve(lang, row, draft, decisions, neighbors):
    if replacement(lang, row):
        row["holds"] = ["source_corruption"]
        return ["staged_source_correction"]
    if lang != "ja" or row["holds"] != ["contextual_reading_review"]:
        return []
    fixed = restore(row, draft, decisions["retry"]["ja"])
    if not fixed:
        return []
    row.update(fixed)
    return ["contextual_span"] + retry(lang, row, draft, decisions, neighbors)
