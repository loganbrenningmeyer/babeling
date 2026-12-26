"""Stage 4 reconciliation. Keep original reader coordinates and unresolved holds."""

import hashlib
import json
import re
from pathlib import Path

from arabic_numbers import spoken as number_reading

from .clauses import PAUSE, plan, seconds
from .limits import qwen_budget
from .plan import END
from .policies import japanese
from .refine import classify

ROUTINE = {"ja": 224, "ko": 274, "pt": 618}
MARKS = re.compile(r"ً|ٌ|ٍ|َ|ُ|ِ|ّ|ْ|ٰ")


def eligible(lang, p):
    return bool(
        p["spoken"]
        and not p["holds"]
        and len(p["spoken"]) <= ROUTINE[lang]
        and (lang != "ja" or p.get("target") and p.get("alternate"))
        and all(
            qwen_budget(lang, t)["fits"] for t in (p["spoken"], p.get("alternate")) if t
        )
    )


def cuts(lang, text):
    offsets = []
    for m in END.finditer(text):
        if classify(lang, text, m) != "unresolved":
            continue
        i = m.start()
        if i == 0 or text[i - 1] in ".…":
            return None
        if text[i] == ".":
            token = MARKS.sub("", text[:i].split()[-1])
            if lang == "ko":
                if not re.search("[가-힣]$", token):
                    return None
            elif lang == "pt":
                if token in ("St.", "St"):
                    continue
                if token in (
                    "etc",
                    "ex",
                    "vol",
                    "cap",
                    "fig",
                    "pág",
                ) or not re.fullmatch(r"[a-záéíóúãõâêôàç]{2,}", token):
                    return None
            elif lang == "ar":
                if len(token) < 3:
                    return None
            else:
                return None
        if lang != "ja" and not text[m.end() - 1].isspace():
            return None
        offsets.append(len(text[: m.end()].rstrip()))
    return offsets


def split(
    lang,
    row,
    p,
    labels=None,
    *,
    indexed=False,
    reviewed_initial=False,
    approved_targets=None,
    target_key=None,
):
    if set(p["holds"]) - {"check_internal_boundary", "long_prompt"} or not p["spoken"]:
        return None
    start, end = p["span"]
    raw = row["text"][start:end]
    surfaces = [raw, p["spoken"]]
    if lang == "ja":
        if not p.get("alternate"):
            return None
        surfaces.append(p["alternate"])
    elif (labels is None or lang == "ar") and MARKS.sub("", raw) != MARKS.sub(
        "", p["spoken"]
    ):
        return None
    if labels is not None:
        matches = [list(END.finditer(t)) for t in surfaces]
        if not re.fullmatch("[SK]+", labels) or any(
            len(g) != len(labels) for g in matches
        ):
            return None
        if any(
            [m[0].strip() for m in g] != [m[0].strip() for m in matches[0]]
            for g in matches
        ):
            return None
        if any(
            c == "S"
            and (
                not m.start()
                or classify(lang, raw, m) == "title"
                or (
                    raw[m.start() - 1] == "."
                    and not (
                        indexed
                        and lang in ("pt", "ko")
                        and all(
                            re.search(r"[!?]\.\.$", t[: g[i].start()])
                            and g[i][0].startswith(". ")
                            for t, g in zip(surfaces, matches, strict=True)
                        )
                    )
                )
                or (
                    m[0].startswith(".")
                    and not reviewed_initial
                    and re.search(r"(?<!\w)[A-Z]$", raw[: m.start()])
                )
            )
            for i, (m, c) in enumerate(zip(matches[0], labels, strict=True))
        ):
            return None
        if "S" not in labels:
            return [
                p | {"holds": [h for h in p["holds"] if h != "check_internal_boundary"]}
            ]
        boundaries = [
            [
                len(t[: m.end()].rstrip())
                for m, c in zip(g, labels, strict=True)
                if c == "S"
            ]
            for t, g in zip(surfaces, matches, strict=True)
        ]
    else:
        boundaries = [cuts(lang, t) for t in surfaces]
    if (
        lang == "pt"
        and boundaries[0] == []
        and re.search(r"\bSt\. ", raw)
        and raw == p["spoken"]
    ):
        return [
            p | {"holds": [h for h in p["holds"] if h != "check_internal_boundary"]}
        ]
    if not boundaries[0] or any(c is None for c in boundaries):
        return None
    reference = [raw[x - 1] for x in boundaries[0]]
    if any(
        [t[x - 1] for x in c] != reference
        for t, c in zip(surfaces, boundaries, strict=True)
    ):
        return None
    result = []
    previous = [0] * len(surfaces)
    for ends in zip(
        *[c + [len(t)] for t, c in zip(surfaces, boundaries, strict=True)], strict=True
    ):
        chunks = [
            t[a:b].strip() for t, a, b in zip(surfaces, previous, ends, strict=True)
        ]
        if not all(any(x.isalnum() for x in s) for s in chunks):
            return None
        begins = [
            b - len(t[a:b].lstrip())
            for t, a, b in zip(surfaces, previous, ends, strict=True)
        ]
        a = start + begins[0]
        b = a + len(chunks[0])
        if not any(a <= w["span"][0] < w["span"][1] <= b for w in row["words"]):
            return None
        if any(x < a < y or x < b < y for x, y in (w["span"] for w in row["words"])):
            return None
        q = {"holds": [], "span": [a, b], "spoken": chunks[1]}
        if lang == "ja":
            from ja_stage import phonetic

            q.update(alternate=chunks[2], target=phonetic(chunks[1]))
            if not q["target"]:
                return None
        if lang == "ar":
            offset = p["reading_span"][0] + begins[1]
            q["reading_span"] = [offset, offset + len(chunks[1])]
        result.append(q)
        previous = ends
    if lang == "ja" and "".join(q["target"] for q in result) != p["target"]:
        if not approved_targets or not target_key:
            return None
        from .review_catalog import digest

        candidate = "".join(q["target"] for q in result)
        if approved_targets.get(digest(target_key + [p["target"], candidate])) != "B":
            return None
    return result


def recover_names(draft):
    """Restore only unowned, fully spelled katakana names with exact kana evidence."""
    from japanese import kana

    if not draft or not draft["holds"]:
        return draft
    pending = []
    words = list(draft["audio_words"])
    for a, w in draft["holds"]:
        b = a + len(w)
        reading = kana(w.replace("・", ""))
        if (
            not re.fullmatch(r"[ァ-ヶー]+(?:・[ァ-ヶー]+)+", w)
            or draft["ja"][a:b] != w
            or reading not in draft["full"]
            or not 0 < len(reading) <= 46
            or any(x < b and a < y for x, y, _, _ in words)
        ):
            pending.append([a, w])
        else:
            words.append([a, b, w, reading])
    return draft | {"audio_words": sorted(words), "holds": pending}


def recover_amounts(row):
    """Restore numeric word gaps only when verified by the full contextual target."""
    from ja_stage import phonetic
    from japanese import kana

    from .policies import unit

    added = 0
    for m in re.finditer(r"(?<![0-9,])[0-9]{1,3}(?:,[0-9]{3})+(?=フラン)", row["text"]):
        a, b = m.span()
        if any(x < b and a < y for x, y in (w["span"] for w in row["words"])):
            continue
        reading = phonetic(m[0].replace(",", ""))
        if not reading or not any(
            p["span"][0] <= a < b <= p["span"][1] and reading + "ふらん" in p["target"]
            for p in row["narration"]
        ):
            continue
        row["words"].append(
            unit(
                a,
                b,
                kana(reading, True),
                target=reading,
                alternate=kana(reading, True) + "。",
            )
        )
        added += 1
    if added:
        row["words"].sort(key=lambda w: w["span"])
    return added


def restore_japanese(row, draft, answers):
    if row["holds"] != ["contextual_reading_review"] or not draft or not draft["holds"]:
        return False
    draft = recover_names(draft)
    if (
        draft["holds"]
        and draft["holds"] != [[0, "manual passage review"]]
        and not agreement(draft, answers)
    ):
        return False
    if not (
        draft["full"]
        and draft["audio_words"]
        and not re.search("[a-zA-Z]", row["text"])
    ):
        return False
    words, parts, holds, evidence = japanese(
        {"ja": row["text"], "src": row["source"]}, draft | {"holds": []}
    )
    if holds or len(parts) != 1 or not words or parts[0]["holds"]:
        return False
    p = parts[0]
    if END.search(row["text"]):
        p["holds"].append("check_internal_boundary")
    if row["neighbors"]:
        p["holds"].append("check_neighbor")
    row.update(words=words, narration=parts, holds=[], evidence=evidence)
    return True


def reconcile(lang, r, draft=None, answers=None, forms=None):
    changes = []
    if (
        lang == "ja"
        and r["holds"] == ["contextual_reading_review"]
        and r["evidence"] == [[0, "manual passage review"]]
        and re.fullmatch(r"[「」『』―—…＊*。！？、・\s]+", r["text"])
    ):
        r["holds"] = ["silent"]
        return ["punctuation_only"]
    if lang == "ja" and restore_japanese(r, draft, answers or {}):
        changes.append(
            "japanese_length_only"
            if draft["holds"] == [[0, "manual passage review"]]
            else "confirmed_reading"
        )
    if r["holds"]:
        return changes
    if lang == "ar" and forms and number_words(r, forms):
        changes.append("numeric_word_group")
    if lang == "pt" and r["location"].split(":")[0] in (
        "la-zorra-y-las-uvas",
        "la-cigarra-y-la-hormiga",
    ):
        notes = list(re.finditer(r"\[\d+\]", r["text"]))
        if (
            notes
            and [x[0] for x in notes] == re.findall(r"\[\d+\]", r["source"])
            and len(r["narration"]) == 1
        ):
            p = r["narration"][0]
            stripped = re.sub(r"\s*\[\d+\]", "", r["text"]).strip()
            if not stripped and r["source"].strip() == r["text"].strip():
                r.update(holds=["reviewed_exclusion"], words=[], narration=[])
                return ["footnote_only"]
            if (
                "reading_review" in p["holds"]
                and not any(c.isdigit() for c in stripped)
                and p["span"] == [0, len(r["text"])]
            ):
                p["spoken"] = stripped
                p["holds"].remove("reading_review")
                r["words"] = [
                    w
                    for w in r["words"]
                    if not any(
                        n.start() <= w["span"][0] < w["span"][1] <= n.end()
                        for n in notes
                    )
                ]
                changes.append("footnote_marker")
    if lang in ("ko", "pt") and reviewed(lang, r, forms or {}):
        changes.append("reviewed_reading")
    if lang == "ja":
        keep = []
        for w in r["words"]:
            s = r["text"][slice(*w["span"])]
            if not s.strip() or (
                w.get("target") == "きごう" and not any(c.isalnum() for c in s)
            ):
                changes.append("nonlexical_symbol")
            else:
                keep.append(w)
        r["words"] = keep
        if recover_amounts(r):
            changes.append("confirmed_currency")
        if any(
            c.isalnum()
            for a, b in zip(
                [0] + [w["span"][1] for w in r["words"]],
                [w["span"][0] for w in r["words"]] + [len(r["text"])],
                strict=True,
            )
            for c in r["text"][a:b]
        ):
            r["holds"].append("missing_word_ownership")
            return changes
        if not keep:
            r["holds"].append(
                "missing_word_ownership"
                if any(c.isalnum() for c in r["text"])
                else "silent"
            )
            return changes
    units = []
    for p in r["narration"]:
        if lang == "ar" and "numeric_review" in p["holds"]:
            source = r["evidence"][slice(*p["reading_span"])]
            if source == p["spoken"]:
                t = number_reading(source)
                if not any(c.isdigit() for c in t):
                    p["spoken"] = t
                    p["holds"].remove("numeric_review")
                    changes.append("whole_number_reading")
        parts = split(lang, r, p) if "check_internal_boundary" in p["holds"] else None
        if parts:
            changes.append("aligned_terminators")
        for q in parts or [p]:
            if lang != "ar":
                if "long_prompt" in q["holds"]:
                    q["holds"].remove("long_prompt")
                    changes.append("rebudget")
                if not q["holds"] and not eligible(lang, q):
                    q["holds"].append("monitored_whole")
            units.append(q)
    r["narration"] = units
    return changes


PAIRED = json.loads(Path(__file__).with_name("arabic_catalog_pauses.json").read_text())


def arabic_plan(row, unit):
    parts, status = plan(row, unit)
    if status != "needs_linguistic_review":
        return parts, status
    lo, hi = unit["span"]
    raw = row["text"][lo:hi]
    t = unit["spoken"]
    cuts = PAIRED.get(hashlib.sha256((raw + "\0" + t).encode()).hexdigest())
    if not cuts:
        return parts, status
    a = b = 0
    for x, y in [*cuts, [len(raw), len(t)]]:
        if not (a < x <= len(raw) and b < y <= len(t)):
            raise ValueError("Invalid paired boundary")
        printed = raw[a:x].lstrip()
        prompt = t[b:y].lstrip()
        if (
            not printed
            or not 2 <= seconds(prompt) <= 12
            or (x < len(raw) and raw[x - 1] != "—" and not raw[x].isspace())
            or (y < len(t) and t[y - 1] != "—" and not t[y].isspace())
        ):
            raise ValueError("Unsafe paired boundary")
        parts.append(
            {
                "span": [lo + x - len(printed), lo + x],
                "spoken": prompt,
                "holds": [],
                "pause": PAUSE.get(prompt[-1], 130) if x < len(raw) else 0,
            }
        )
        a, b = x, y
    return parts, "paired_clauses"


def number_words(row, forms):
    import arabic

    t = row["evidence"]
    raw = row["text"]
    if not any(c.isdigit() for c in raw):
        return False
    starts = [i for i, c in enumerate(raw) if not arabic.MARK.fullmatch(c)] + [len(raw)]
    ranks = [0]
    for c in t:
        ranks.append(ranks[-1] + int(not arabic.MARK.fullmatch(c)))
    out = []
    for kind, a, b in arabic.units(t):
        if kind != "word":
            continue
        s = t[a:b]
        value = forms.get("word|" + s, s)
        if any(c.isdigit() for c in value):
            return False
        out.append(
            {
                "span": [starts[ranks[a]], starts[ranks[b]]],
                "reading_span": [a, b],
                "spoken": value,
                "holds": [],
            }
        )
    if not out or out == row["words"]:
        return False
    row["words"] = out
    return True


def agreement(d, answers):
    """Require the source-aware cached answer to confirm every held word."""
    import ja_luna

    if not d.get("luna") or d["luna"]["key"] != ja_luna.key(d):
        return False
    if any(old != new for _, _, old, new in d["luna"]["conflicts"]):
        return False
    answer = answers.get(d["luna"]["key"], "")
    full, *readings = answer.split("|")
    spans = ja_luna.spans(d)
    if full != d["luna"]["full"] or len(spans) != len(readings):
        return False
    proposal = {(a, w): r for (a, b, w), r in zip(spans, readings, strict=True)}
    actual = {(a, w): r for a, b, w, r in d["words"]}
    return all(
        (a, w) in actual and proposal.get((a, w)) == actual[a, w]
        for a, w in d["holds"]
        if w != "manual passage review"
    )


def reviewed(lang, row, roman):
    from expansion_readings import automatic

    text = row["text"]
    evidence = row["evidence"] or {}
    if lang == "ko":
        match = re.match(r"(?:우화 )?(II|III|IV|VI)(?= |$)", text)
        if not match or not re.search(r"\b" + match[1] + r"\b", row["source"]):
            return False
        value = roman.get(match[1])
        if not value:
            return False
        for p in [*row["words"], *row["narration"]]:
            if "reading_review" not in p["holds"]:
                continue
            a, b = p["span"]
            if not a <= match.start(1) < match.end(1) <= b:
                continue
            p["spoken"] = text[a : match.start(1)] + value + text[match.end(1) : b]
            p["holds"].remove("reading_review")
            if END.search(text[a:b]) and "check_internal_boundary" not in p["holds"]:
                p["holds"].append("check_internal_boundary")
        return True
    if lang != "pt" or len(row["narration"]) != 1:
        return False
    p = row["narration"][0]
    if "reconcile_reviewed_parts" in p["holds"] and evidence.get("break"):
        a, b = p["span"]
        m = evidence["break"]
        if not a < m < b:
            return False
        forms = evidence.get("forms", {})
        pieces = [text[a:m].strip(), text[m:b].strip()]
        if set(forms) - {"passage|" + x for x in pieces}:
            return False
        parts = [
            forms.get("passage|" + x) or automatic("pt", "passage", x) for x in pieces
        ]
        if not all(parts):
            return False
        if " ".join(parts) != p["spoken"] and not forms:
            return False
        p["spoken"] = " ".join(parts)
        p["holds"] = [
            h
            for h in p["holds"]
            if h not in ("reading_review", "reconcile_reviewed_parts")
        ]
        return True
    return False
