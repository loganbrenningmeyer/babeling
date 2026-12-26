"""Read-only adapters. Coordinates always refer to the unchanged reader target."""

import json
import re

import arabic
import expansion
import ja_expansion
from expansion_readings import automatic
from prepare import digest, here


def address(row):
    return ":".join(str(row[k]) for k in ("book", "page", "paragraph", "id"))


def unit(a, b, spoken, reason=None, **extra):
    return {
        "span": [a, b],
        "spoken": spoken,
        "holds": [reason] if reason else [],
        **extra,
    }


def qwen(lang, row, forms, decision):
    text = row[lang]
    if decision and decision["target_sha"] != digest(text.encode()):
        return [], [], ["stale_review"], None
    stop = decision.get("stop", len(text))
    cut = decision.get("break")
    if not 0 <= stop <= len(text) or cut is not None and not 0 < cut < stop:
        raise ValueError("Invalid reviewed bounds")
    region = text[:stop]

    def make(kind, a, b):
        original = text[a:b]
        key = kind + "|" + original
        location = f"{address(row)}:{a}:{b}|{key}"
        spoken = forms.get(location, forms.get(key, decision.get("forms", {}).get(key)))
        if spoken is None:
            spoken = automatic(lang, kind, original)
        if not isinstance(spoken, str) or not expansion.WORD.search(spoken):
            return unit(a, b, None, "reading_review")
        return unit(a, b, spoken)

    words = [make("word", *m.span()) for m in expansion.WORD.finditer(region)]
    passages = []
    if words:
        a = len(region) - len(region.lstrip())
        b = len(region.rstrip())
        passage = make("passage", a, b)
        # A reviewed fragment reading cannot be silently applied to a new whole prompt.
        if cut or any(
            k.startswith("passage|") and k != "passage|" + text[a:b]
            for k in decision.get("forms", {})
        ):
            passage["holds"].append("reconcile_reviewed_parts")
        # Split only plain Korean declaratives with an intact one-to-one
        # prompt. Never move a reviewed or contextual reading to new bounds.
        if (
            lang == "ko"
            and not decision
            and not forms
            and passage["spoken"] == text[a:b]
            and not re.search(r"""["“”‘’「」『』()]""", region)
        ):
            for m in re.finditer(r"(?<=다\.)\s+(?=[가-힣])", region):
                passages.append(make("passage", a, m.start()))
                a = m.end()
            passages.append(make("passage", a, b))
        else:
            passages.append(passage)
    return words, passages, [], decision or None


def vocalized(row, cache, forms):
    text = row["ar"]
    voice = cache.get(arabic.key(row))
    if not arabic.valid(text, voice) or not voice:
        return [], [], ["vocalization_review"], None
    # Project through the diacritic-free text, including marks on the preceding letter.
    starts = [i for i, c in enumerate(text) if not arabic.MARK.fullmatch(c)] + [
        len(text)
    ]
    ranks = [0]
    for c in voice:
        ranks.append(ranks[-1] + int(not arabic.MARK.fullmatch(c)))

    def make(kind, a, b):
        original = voice[a:b]
        spoken = forms.get(kind + "|" + original, original)
        return unit(
            starts[ranks[a]],
            starts[ranks[b]],
            spoken,
            "numeric_review" if any(c.isdigit() for c in spoken) else None,
            reading_span=[a, b],
        )

    words = [
        make("word", *m.span())
        for m in re.finditer(r"[\wً-ْٰ]+", voice)
        if any(c.isalnum() for c in m[0])
    ]
    return words, [make("passage", 0, len(voice))] if words else [], [], voice


def japanese(row, draft):
    if not draft or draft["source"] != row["src"] or draft["ja"] != row["ja"]:
        return [], [], ["missing_or_stale_draft"], None
    if draft["holds"] or any(len(w[3]) > 46 for w in draft["audio_words"]):
        return [], [], ["contextual_reading_review"], draft["holds"]
    words, passages = [], []
    for kind, a, b, spoken, target, alternate in ja_expansion.units({"draft": draft}):
        items = words if kind == "word" else passages
        items.append(unit(a, b, spoken, target=target, alternate=alternate))
    if any(row["ja"][a:b] != w for a, b, w, _ in draft["audio_words"]):
        return [], [], ["stale_word_span"], None
    if len(passages) > 1:
        for p in passages:
            p["holds"].append("reconcile_reviewed_parts")
    return words, passages, [], draft["key"]


def adapter(lang):
    home = expansion.OUT / lang
    if lang == "ar":
        cache = arabic.read(arabic.OUT / "readings.json")
        forms = arabic.numeric_forms(arabic.OUT)
        return lambda row: vocalized(row, cache, forms)
    if lang == "ja":
        drafts = {}
        path = home / "readings/draft.jsonl"
        with path.open() as f:
            for d in map(json.loads, f):
                loc = (d["book"], d["page"], d["par"], d["sent"])
                if loc in drafts:
                    raise ValueError("Duplicate Japanese draft")
                drafts[loc] = d
        return lambda row: japanese(
            row, drafts.get(tuple(row[k] for k in ("book", "page", "paragraph", "id")))
        )
    decisions = arabic.read(here / "reviewed-prompts.json")[lang]
    forms = arabic.read(home / "forms.json") if (home / "forms.json").exists() else {}
    return lambda row: qwen(lang, row, forms, decisions.get(address(row), {}))
