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


# Conservative subset exercised with Aseel. Never drop an unsupported modifier.
_PHONES = frozenset(
    {
        "i",
        "q",
        "r",
        "ʕ",
        "l",
        "u",
        "b",
        "h",
        "m",
        "t",
        "ʔ",
        "aː",
        "n",
        "iː",
        "ð",
        "ʃ",
        "s",
        "a",
        "j",
        "k",
    }
)
# Plain-text fallback is opt-in, never inferred from a sparse dictionary hit.
_PLAIN = frozenset({"هنا", "هناك", "ماذا", "هذا", "هذه", "لماذا", "مرحبا"})
_LETTERS = re.compile("[ء-غف-يً-ْٰـ]{1,96}")


def phones(ipa):
    """Tokenize only losslessly supported dictionary IPA. Keep display IPA intact."""
    if not ipa:
        return None
    units = re.findall(r"[aiu]ː|[^.]", ipa)
    if not 1 <= len(units) <= 64 or not all(u in _PHONES for u in units):
        return None
    return " ".join(units)


def has_readings(db):
    return bool(
        db.execute(
            "select 1 from sqlite_master where type='table' and name='ar_reading'"
        ).fetchone()
    )


def reading(db, word, source):
    """Resolve the original surface again at playback. Never trust client-supplied IPA."""
    if not _LETTERS.fullmatch(word):
        return None
    key = MARKS.sub("", word)
    if not key:
        return None
    if source == 0:
        if (
            word in _PLAIN
            and not db.execute(
                "select 1 from ar_reading where form=? limit 1", (key,)
            ).fetchone()
        ):
            return {"source": 0, "vocalized": None, "ipa": None, "guidance": "plain"}
        return None
    rows = db.execute(
        "select vocalized,ipa,kind from ar_reading where form=? and source_id=?",
        (key, source),
    )
    matches = [(v, ipa, kind) for v, ipa, kind in rows if compatible(word, v)]
    if not matches:
        return None
    # Prefer the selected headword's citation form. A mark in the original can
    # exclude it. Otherwise require consensus except for optional case endings.
    heads = [m for m in matches if m[2] == "canonical"]
    options = heads or matches
    v, ipa, _ = min(options, key=lambda m: len(m[0]))
    # Bare -ي may be a possessive ending ("my book") even if the only
    # indexed form is the construct dual. Require explicit evidence for -ay.
    if (
        not heads
        and v.endswith("َيْ")
        and not unicodedata.normalize("NFC", word).endswith("َيْ")
    ):
        return None
    if any(not compatible(v, x) for x, _, _ in options):
        return None
    return {
        "source": source,
        "vocalized": v,
        "ipa": ipa,
        "guidance": "ipa" if phones(ipa) else "vowels",
    }


def select_reading(lookup, word, meanings):
    if not meanings:
        return None
    sources = dict.fromkeys(int(m["id"].split(":")[2]) for m in meanings)
    options = [lookup(word, s) for s in sources]
    if not any(options):
        return lookup(word, 0)
    # Multiple unresolved meanings may share a sound, e.g. a name and a noun.
    if not all(options) or len({r["vocalized"] for r in options}) != 1:
        return None
    if len({r["ipa"] for r in options if r["ipa"]}) > 1:
        return None
    return next((r for r in options if r["ipa"]), options[0])
