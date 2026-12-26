"""Stage 4H. Location and input-bound readings and aligned clause starts."""

import hashlib
import itertools
import json
import re
from copy import deepcopy
from pathlib import Path

from .clauses import seconds
from .focused import ja_units
from .limits import REFERENCES, silma_budget
from .reconcile_catalog import eligible
from .stage4 import validate

RULES = json.loads(Path(__file__).with_suffix(".json").read_text())


def japanese(r, readings):
    text = r["text"]
    # Blank editorial note references without shifting any original offset.
    text = re.sub(r"\[1[56]\]", lambda m: " " * len(m[0]), text)
    text = re.sub(r"(?<=[A-Z])\.", " ", text)
    text = re.sub(r"(?<=\d)-(?=\d)", "、", text)
    # Disambiguate 一組 + 手に取り from the tokenizer's martial-arts 組手.
    insert = text.find("一組手")
    if insert >= 0:
        insert += 2
        text = text[:insert] + "、" + text[insert:]
    words = []
    parts = []
    for m in re.finditer(r"[^。]+(?:。[」』]*)?", text):
        chunk = m[0]
        if not chunk.strip():
            continue
        edits = [(chunk.index(w), w, v) for w, v in readings.items() if w in chunk]
        result = ja_units(dict(r, text=chunk), edits)
        if not result or result[2]:
            raise ValueError(chunk)
        for units, dest in zip(result[:2], (words, parts)):
            for u in units:
                u["span"] = [
                    n + m.start() - int(insert >= 0 and n + m.start() > insert)
                    for n in u["span"]
                ]
                dest.append(u)
    r.update(words=words, narration=parts)


def arabic(r, cuts):
    text = r["text"]
    spoken = r["narration"][0]["spoken"]
    for a, b in [
        ("T. G.", "تِي جِي"),
        ("ج. م.", "جَيْ إِمْ"),
        ("ج. كَ", "جَيْ كَ"),
        ("م. وَهُوَ", "إِمْ. وَهُوَ"),
        ("chief engineer", "رَئِيسُ الْمُهَنْدِسِينَ"),
        (" [سِتَّة عَشَر]", ""),
    ]:
        spoken = spoken.replace(a, b)
    names = {
        "T": "تِي",
        "G": "جِي",
        "ج": "جَيْ",
        "م": "إِمْ",
        "chief": "رَئِيسُ",
        "engineer": "الْمُهَنْدِسِينَ",
    }
    r["words"] = [w for w in r["words"] if text[slice(*w["span"])] != "16"]
    for w in r["words"]:
        w["spoken"] = names.get(w["spoken"], w["spoken"])
    edges = (
        [(0, 0, False)]
        + [(text.index(a), spoken.index(b), bool(s)) for a, b, *s in cuts]
        + [(len(text), len(spoken), True)]
    )
    parts = []
    pieces = []
    for (a, b, _), (x, y, end) in itertools.pairwise(edges):
        prompt = spoken[b:y].rstrip()
        if not 2 <= seconds(prompt) <= 12 or not all(
            silma_budget(prompt, v)["fits"] for v in REFERENCES
        ):
            raise ValueError((seconds(prompt), prompt))
        pieces.append(
            {
                "span": [a, a + len(text[a:x].rstrip())],
                "spoken": prompt,
                "holds": [],
                "pause": 0 if end else 160,
            }
        )
        if end:
            parts.append(
                {
                    "span": [pieces[0]["span"][0], pieces[-1]["span"][1]],
                    "spoken": " ".join(p["spoken"] for p in pieces),
                    "holds": [],
                    "reviewed_clauses": pieces,
                }
            )
            pieces = []
    for w in r["words"]:
        if (
            sum(
                piece["span"][0] <= w["span"][0] < w["span"][1] <= piece["span"][1]
                for part in parts
                for piece in part["reviewed_clauses"]
            )
            != 1
        ):
            raise ValueError("Unowned Arabic word")
    r["narration"] = parts


def repair(original, rule):
    r = deepcopy(original)
    if (
        r["location"] != rule["location"]
        or hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()
        != rule["digest"]
    ):
        raise ValueError("Stale target")
    lang = rule["lang"]
    if lang == "ja":
        japanese(r, rule["readings"])
    elif lang == "ar":
        arabic(r, rule["cuts"])
    else:
        (p,) = r["narration"]
        p.update(spoken=p["spoken"].lstrip("! "), holds=[])
    r.update(status="planned", holds=[], evidence=rule["digest"])
    validate(r)
    if not r["words"] or not r["narration"] or any(w["holds"] for w in r["words"]):
        raise ValueError("Missing units")
    if lang != "ar" and not all(eligible(lang, p) for p in r["narration"]):
        raise ValueError("Not eligible")
    return r
