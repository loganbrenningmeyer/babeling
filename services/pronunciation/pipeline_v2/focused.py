"""Digest-bound 4F edition and pronunciation repairs. No live catalog writes."""

import hashlib
from copy import deepcopy

from .plan import END
from .policies import japanese, qwen, vocalized
from .reconcile_catalog import eligible, reconcile, split
from .review_catalog import digest, identity


def ja_units(r, edits):
    import re

    from ja_fragments import playback_words
    from ja_stage import resolve

    book, page, par, sent = r["location"].split(":")
    t = r["text"]
    overrides = {i: (w, v) for i, w, v in edits}
    try:
        draft = resolve(
            {
                "book": book,
                "page": int(page),
                "par": int(par),
                "sent": int(sent),
                "ja": t,
                "source": r["source"],
            },
            overrides=overrides,
        )
    except ValueError:
        return None
    if (
        draft["holds"]
        or not draft["full"]
        or re.search("[a-zA-ZＡ-Ｚａ-ｚ]", draft["katakana"])
    ):
        return None
    draft.update(audio_words=playback_words(draft), key=digest([t, r["source"], edits]))
    return japanese({"src": r["source"], "ja": t}, draft)


def revise_split(lang, r, rule):
    from ja_stage import phonetic
    from japanese import kana

    if r["holds"] or len(r["narration"]) != 1:
        return False
    p = r["narration"][0]
    if p["holds"] != ["check_internal_boundary"]:
        return False
    text = r["text"]
    if p["span"] != [0, len(text)]:
        return False
    if lang == "ja":
        w, v = rule["w"], rule["v"]
        if any(s.count(w) != 1 for s in (text, p["spoken"], p["alternate"])):
            return False
        p["spoken"] = p["spoken"].replace(w, kana(v, True))
        p["alternate"] = p["alternate"].replace(w, v)
        if w.startswith("金"):
            # Every isolated 金 in these two bound passages refers to money.
            for word in r["words"]:
                if text[slice(*word["span"])] == "金":
                    word.update(spoken="カネ", target="かね", alternate="カネ。")
            p["spoken"] = p["spoken"].replace("金を使い", "カネを使い")
            p["alternate"] = p["alternate"].replace("金を使い", "かねを使い")
        chunks = END.sub(lambda m: m[0] + "¦", p["spoken"]).split("¦")
        p["target"] = "".join(phonetic(s.strip()) for s in chunks)
    else:
        if text != p["spoken"] or len(list(END.finditer(text))) != 1:
            return False
    parts = split(
        lang,
        r,
        p,
        "S" * len(list(END.finditer(text))),
        indexed=True,
        reviewed_initial=rule["mode"] == "initial",
    )
    if not parts or len(parts) < 2:
        return False
    if any(not eligible(lang, q) for q in parts):
        return False
    r["narration"] = parts
    return True


def reviewed_pause(lang, r, anchor):
    from ja_stage import phonetic

    from .policies import unit

    if r["holds"] or len(r["narration"]) != 1:
        return False
    p = r["narration"][0]
    t = r["text"]
    if p["holds"] != ["check_internal_boundary"] or p["span"] != [0, len(t)]:
        return False
    if lang == "pt" and (t != p["spoken"] or t.count("... ") != 1):
        return False
    if anchor is None:
        if lang != "pt" or "... E " not in t:
            return False
        p["holds"] = []
        if not eligible(lang, p):
            p["holds"] = ["monitored_whole"]
        return True
    surfaces = [t, p["spoken"]]
    if lang == "ja":
        surfaces.append(p["alternate"])
    chunks = []
    for s in surfaces:
        if anchor not in s:
            return False
        i = s.index(anchor) + len(anchor)
        if not s[i:].strip():
            return False
        chunks.append([s[:i], s[i:].lstrip()])
    parts = []
    for j in range(2):
        raw = chunks[0][j]
        a = 0 if j == 0 else len(t) - len(raw)
        b = a + len(raw)
        if not any(a <= w["span"][0] < w["span"][1] <= b for w in r["words"]):
            return False
        if any(x < a < y or x < b < y for x, y in (w["span"] for w in r["words"])):
            return False
        q = unit(a, b, chunks[1][j])
        if lang == "ja":
            q.update(alternate=chunks[2][j], target=phonetic(q["spoken"]))
        if not eligible(lang, q):
            return False
        parts.append(q)
    if lang == "ja" and "".join(q["target"] for q in parts) != p["target"]:
        return False
    r["narration"] = parts
    return True


def rebuild(lang, r, rule, forms):
    mode = rule["mode"]
    if mode == "ellipsis":
        return reviewed_pause(lang, r, rule["cut"])
    if mode == "silent":
        if r["text"] not in ("[", "［", "[211]"):
            return False
        r.update(holds=["reviewed_exclusion"], words=[], narration=[])
        return True
    if mode in ("split", "initial", "sentence"):
        return revise_split(lang, r, rule)
    before = r["text"]
    t = rule["text"]
    if mode == "trim":
        if before.rstrip("}").rstrip() != t or not before.endswith("}"):
            return False
        p = r["narration"][-1]
        for key in ("spoken", "alternate"):
            if p.get(key):
                p[key] = p[key].removesuffix("}").rstrip()
        p["span"][1] = len(t)
        if lang == "ar":
            r["evidence"] = r["evidence"].removesuffix("}").rstrip()
            p["reading_span"][1] = len(r["evidence"])
        if isinstance(r["evidence"], dict) and "stop" in r["evidence"]:
            r["evidence"]["stop"] = len(t)
    else:
        r["text"] = t
        if lang == "ja":
            units = ja_units(r, rule.get("edits", []))
            if not units:
                return False
        elif lang == "ar":
            import arabic

            voice = r["evidence"].replace("بِافْتِرَا��ي", "بِافْتِرَائِهِ")
            row = {"src": r["source"], "ar": t}
            units = vocalized(row, {arabic.key(row): voice}, forms)
        else:
            book, page, par, sent = r["location"].split(":")
            units = qwen(
                lang,
                {
                    "book": book,
                    "page": int(page),
                    "paragraph": int(par),
                    "id": int(sent),
                    lang: t,
                },
                {},
                {},
            )
        words, parts, holds, evidence = units
        if holds or not words or not parts or any(w["holds"] for w in words + parts):
            return False
        r.update(words=words, narration=parts, holds=[], evidence=evidence)
        for p in parts:
            if END.search(t[slice(*p["span"])]):
                p["holds"].append("check_internal_boundary")
            if r["neighbors"]:
                p["holds"].append("check_neighbor")
        reconcile(lang, r)
        if rule.get("cut"):
            reviewed_pause(lang, r, rule["cut"])
    r.update(text=t, target_sha=hashlib.sha256(t.encode()).hexdigest())
    return True


def apply(lang, r, rules, forms):
    rule = rules.get(lang + "|" + r["location"])
    if not rule or rule["bind"] != digest(identity(lang, r)):
        return []
    updated = deepcopy(r)
    if not rebuild(lang, updated, rule, forms):
        return ["focused_unresolved"]
    r.update(updated)
    return ["focused_" + rule["mode"]]
