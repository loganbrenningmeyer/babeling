"""Resolve an Arabic occurrence against the exact sense and its source forms."""

import json
import re
import unicodedata

from .arabic_lookup import MARKS


def compatible(original, candidate):
    """A spelling can add marks but must preserve supplied marks and letters."""

    def clusters(text):
        return re.findall(
            r"[^ً-ْٰ][ً-ْٰ]*", unicodedata.normalize("NFC", text).replace("ـ", "")
        )

    left, right = clusters(original), clusters(candidate)
    return (
        bool(left)
        and len(left) == len(right)
        and all(a[0] == b[0] and set(a[1:]) <= set(b[1:]) for a, b in zip(left, right))
    )


def resolve(db, word, preview):
    """Return None rather than substituting a lemma for a different surface."""
    if not preview or preview["visible"] != 1:
        return None
    sense = preview["meanings"][0]
    key = sense["id"].split(":")
    if key[:2] != ["v3", "en"]:
        return None
    source = int(key[2])
    row = db.execute(
        "select spelling,pos,sounds,forms from dict_evidence where id=? and edition='en'",
        (source,),
    ).fetchone()
    if not row or row[:2] != (sense["lemma"], sense["pos"]):
        return None
    forms = json.loads(row[3])
    canonical = {
        f["form"]
        for f in forms
        if "canonical" in f.get("tags", []) and compatible(word, f["form"])
    }
    if len(canonical) == 1:
        ipa = next(
            (
                s["ipa"].strip("/")
                for s in json.loads(row[2])
                if s.get("ipa", "").startswith("/")
                and not s.get("tags")
                and not s.get("form")
            ),
            None,
        )
        return {
            "vocalized": canonical.pop(),
            "ipa": ipa,
            "source": source,
            "method": "Dictionary",
        }
    # For nouns use the uninflected reading unless the text specifies an ending.
    if sense["pos"] != "noun":
        return None
    variants = {
        f["form"]
        for f in forms
        if compatible(word, f["form"]) and MARKS.search(f["form"])
    }
    if not variants:
        return None
    short = {v for v in variants if len(v) == min(map(len, variants))}
    if len(short) != 1:
        return None
    form = short.pop()
    if any(not compatible(form, v) for v in variants):
        return None
    return {
        "vocalized": form,
        "ipa": None,
        "source": source,
        "method": "Dictionary form",
    }
