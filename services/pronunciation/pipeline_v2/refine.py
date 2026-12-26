"""Stage 1B. Narrow rules on an already validated Stage 1A row."""

import re

from .plan import END, LIMIT
from .policies import unit

TITLE = re.compile(r"(?<!\w)(?:sr|sra|srta|dr|dra|prof|profa)\.$", re.IGNORECASE)
QUOTES = re.compile(r"""["“”«»「」『』()]""")
CUT = {
    "ko": re.compile(r"(?<=[다요])\.\s+(?=[가-힣])"),
    "ar": re.compile(r"(?<=[ء-يً-ْ])\.\s+(?=[ء-ي])"),
    "pt": re.compile(r"(?<=[a-záéíóúãõç])\.\s+(?=[A-ZÀ-Ý])"),
}


def classify(lang, text, match):
    prefix = text[: match.start() + 1]
    if lang == "pt" and TITLE.search(prefix):
        return "title"
    if lang == "ar" and prefix.endswith("...") and not prefix.endswith("...."):
        return "ellipsis"
    return "unresolved"


def japanese_parts(text, p, words, phonetic):
    # Punctuation must line up on all three surfaces. Never infer kana offsets
    # from written character counts, or split a contextual word.
    surfaces = [text, p["spoken"], p["alternate"]]
    pieces = [re.split(r"(?<=。)(?=\w)", t) for t in surfaces]
    if len(pieces[0]) < 2 or len({len(x) for x in pieces}) != 1:
        return None
    out = []
    a = 0
    for raw, spoken, alternate in zip(*pieces, strict=True):
        b = a + len(raw)
        if not any(a <= w["span"][0] < w["span"][1] <= b for w in words):
            return None
        target = phonetic(spoken)
        if not target:
            return None
        out.append(unit(a, b, spoken, target=target, alternate=alternate))
        a = b
    if "".join(x["target"] for x in out) != p["target"]:
        return None
    return out


def natural_parts(lang, r, p):
    text = r["text"]
    if p["span"] != [0, len(text)] or QUOTES.search(text):
        return None
    if lang == "ja":
        from ja_stage import phonetic

        return japanese_parts(text, p, r["words"], phonetic)
    matches = list(CUT[lang].finditer(text))
    if not matches or any(
        m.start() not in {x.start() for x in matches} for m in END.finditer(text)
    ):
        return None
    if lang == "ar":
        import arabic

        if p["spoken"] != r["evidence"]:
            return None
        raw = arabic.MARK.sub("", text)
        spoken = arabic.MARK.sub("", p["spoken"])
        if raw != spoken:
            return None
    elif r["evidence"] or p["spoken"] != text:
        return None
    out = []
    a = cursor = 0
    for m in [*matches, None]:
        b = m.start() + 1 if m else len(text)
        snippet = text[a:b]
        if m and lang in ("pt", "ar"):
            # Exclude initials, titles, abbreviations and single-letter names.
            last = snippet[:-1].split()[-1]
            if lang == "ar":
                last = arabic.MARK.sub("", last)
                if len(last) < 3:
                    return None
            elif not re.fullmatch(r"[a-záéíóúãõâêôàç]{5,}", last):
                return None
        if lang == "ar":
            end = p["spoken"].find(".", cursor) + 1 if m else len(p["spoken"])
            piece = p["spoken"][cursor:end]
            if arabic.MARK.sub("", piece) != arabic.MARK.sub("", snippet):
                return None
            out.append(unit(a, b, piece, reading_span=[cursor, end]))
            cursor = end + (m.end() - b if m else 0)
        else:
            out.append(unit(a, b, snippet))
        if m:
            a = m.end()
    return out


def refine(lang, r):
    if r["holds"] or len(r["narration"]) != 1:
        return "unchanged"
    p = r["narration"][0]
    if "check_internal_boundary" not in p["holds"]:
        return "unchanged"
    text = r["text"][slice(*p["span"])]
    reasons = {classify(lang, text, m) for m in END.finditer(text)}
    if reasons and "unresolved" not in reasons:
        p["holds"].remove("check_internal_boundary")
        rule = next(iter(reasons))
    elif set(p["holds"]) <= {"check_internal_boundary", "long_prompt"} and not any(
        w["holds"] for w in r["words"]
    ):
        parts = natural_parts(lang, r, p)
        if not parts or any(END.search(r["text"][slice(*x["span"])]) for x in parts):
            return "unresolved"
        owners = [
            sum(x["span"][0] <= a < b <= x["span"][1] for x in parts)
            for a, b in (w["span"] for w in r["words"])
        ]
        if not all(n == 1 for n in owners):
            return "unresolved"
        for x in parts:
            if len(x["spoken"]) > LIMIT[lang]:
                x["holds"].append("long_prompt")
        r["narration"] = parts
        rule = "sentence_boundaries"
    else:
        return "unresolved"
    r["status"] = (
        "held" if any(u["holds"] for u in r["words"] + r["narration"]) else "candidate"
    )
    r["refinement"] = rule
    return rule
