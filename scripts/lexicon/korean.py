"""Build an offline Korean V3 release from a verified copy of the Arabic reader."""
import argparse
import gzip
import json
import re
import shutil
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from unicodedata import normalize

from .stage import checksum

BASE = "617024968ec2c481a7b212d917fd34c5189e18f61236bbcc721a45a517f7bbb4"
SOURCES = {
    "ko": "2250c1e2da72eb9af7b9225fc2661a0312016ec6186918bf7bf956a2e7b6ca88",
    "en": "c160b1dadd49b14109c2c1a29a616cc44064a738f91d2b98c1cdf457b90fde7f",
    "it": "e25f28c4f562d4a500ba0a2980ca3b3dfc460c07cfe2d2c321c2b2641d32dd4b",
    "es": "8ca3155e8ecd0f421c1787677e25f5b00b15172c275741f11a71547de2d6df88",
    "de": "509e57bd4a92ae2ff7723634bb38d988d3ca86f7d490495b9ffe241aed27a474",
    "fr": "ae220d95994abb63b7d74746af3cf17533c1286ddb8e51dc743b699b3bc66951",
}
PARTNERS = ("en", "es", "de", "fr", "it", "ar")
SCRIPT = {"ko": "[가-힣]", "ar": "[ء-ي]"}
POS = set("noun verb adj adv pron prep conj det num particle intj name propn phrase proverb postp aux".split())


def clean(text, lang, limit):
    text = normalize("NFC", text.strip())
    if lang == "ko":
        text = re.sub(r"\s*\(부록:[^()]*\)", "", text).strip()
        text = re.sub(r"^~\s*(?:\([a-zA-Z /]+\)\s*)+", "", text)
    if (len(text) <= limit and re.search(SCRIPT.get(lang, "[a-zA-ZÀ-ž]"), text)
            and not re.search(r"[\[\]{}<>|\n]", text)):
        return text
    return ""


def records(edition, data):
    lang, part = data.get("lang_code"), data.get("pos")
    if lang not in (*PARTNERS, "ko") or part not in POS:
        return
    word = clean(data["word"], lang, 100)
    if not word:
        return
    if (lang == "ko") != (edition == "ko"):
        for sense in data.get("senses", []):
            if sense.get("form_of") or "form-of" in sense.get("tags", []):
                continue
            gloss = clean("; ".join(sense.get("glosses", [])), edition, 300)
            if gloss:
                yield 0, lang, word, part, edition, gloss
    if lang != edition:
        return
    for item in data.get("translations", []):
        ref = item.get("lang_code")
        if ref not in (*PARTNERS, "ko") or (ref == "ko") == (lang == "ko"):
            continue
        equivalent = clean(item.get("word", ""), ref, 80)
        if not equivalent or set(item.get("tags", [])) & {"archaic", "obsolete", "rare", "dialectal"}:
            continue
        yield 1, lang, word, part, ref, equivalent
        # Inversion is a last resort, limited to lexical categories and single words.
        if part in {"noun", "verb", "adj", "adv"} and not re.search(r"[\s,;/()]", equivalent):
            yield 2, ref, equivalent, part, lang, word


def collect(folder):
    entries = defaultdict(dict)
    for edition, digest in SOURCES.items():
        path = folder / (edition + (".jsonl" if edition == "en" else ".jsonl.gz"))
        if checksum(path) != digest:
            raise ValueError(f"Unexpected source: {path}")
        print("Reading", path, flush=True)
        with (gzip.open(path) if path.suffix == ".gz" else path.open("rb")) as stream:
            for line, raw in enumerate(stream, 1):
                if edition not in {"en", "ko"} and b'"lang_code": "ko"' not in raw:
                    continue
                for priority, lang, word, pos, ref, gloss in records(edition, json.loads(raw)):
                    key = re.sub("[ـً-ْٰ]", "", word) if lang == "ar" else word
                    group = entries[lang, key.lower(), pos, ref, key]
                    origin = (priority, edition, line)
                    if gloss not in group or priority < group[gloss][0]:
                        group[gloss] = origin
    for uid, ((lang, key, pos, ref, spelling), group) in enumerate(sorted(entries.items()), 1):
        senses = []
        for gloss in sorted(group, key=lambda g: group[g][0]):
            priority, edition, line = group[gloss]
            if priority == 2 and senses and senses[0]["priority"] < 2:
                continue
            senses.append(dict(ordinal=len(senses), gloss=gloss, priority=priority,
                               edition=edition, line=line))
        yield lang, key, pos, ref, uid, spelling, None, json.dumps(senses, ensure_ascii=False)


def build(base, folder, target):
    if target.exists() or checksum(base) != BASE:
        raise ValueError("Use the pinned Arabic release and a fresh destination")
    rows = list(collect(folder))
    target.mkdir(parents=True, exist_ok=False)
    path = target / "definitions.sqlite"
    shutil.copyfile(base, path)
    with closing(sqlite3.connect(path)) as db, db:
        db.executemany("INSERT INTO dict_entries VALUES (?,?,?,?,?,?,?,?)", rows)
        db.execute("CREATE TABLE korean_sources(edition TEXT PRIMARY KEY, sha256 TEXT)")
        db.executemany("INSERT INTO korean_sources VALUES (?,?)", SOURCES.items())
        for lang in PARTNERS:
            for pair in (("ko", lang), (lang, "ko")):
                if not db.execute("SELECT 1 FROM dict_entries WHERE lang=? AND gloss_lang=? LIMIT 1", pair).fetchone():
                    raise ValueError(pair)
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Invalid SQLite release")
    manifest = dict(base=BASE, sources=SOURCES, sha256=checksum(path))
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(manifest["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "folder", "target"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    build(args.base, args.folder, args.target)
