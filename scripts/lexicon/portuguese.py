"""Build an isolated V3 Portuguese extension. No enrichment or publication."""

import gzip
import json
import re
import shutil
import sqlite3
import sys
from pathlib import Path
from collections import defaultdict, Counter
from contextlib import closing
from unicodedata import normalize

from .japanese import clean, POS
from .portuguese_inputs import INPUT, ARCHIVES
from .stage import checksum

try:
    from orjson import loads
except ImportError:
    from json import loads

BASE = Path("work/japanese-reader/definitions.sqlite")
PIN = "4188dd43edcfe17d624c5f046c501f989d76c2f909a55395b7fe830f05c23996"
PARTNERS = "en es fr de it ja ko ar".split()
SPECIAL = {
    "pt": INPUT / "pt.raw",
    "english-pt": INPUT / "en.raw",
    "ar": Path("work/arabic-v3-pilot/pages.jsonl"),
}
EXCLUDE = {
    "archaic",
    "obsolete",
    "rare",
    "dialectal",
    "misspelling",
    "nonstandard",
    "error-unrecognized-form",
    "table-tags",
    "romanization",
    "canonical",
    "alternative",
    "historical",
    "transliteration",
}
PARTS = POS | {"article", "contraction", "interj", "adv_phrase", "prep_phrase"}


def arabic(title, text):
    from .arabic import extract_page

    # Use the established parser on Portuguese sections only.
    for section in re.split(r"(?m)^==(?!=)", text)[1:]:
        if "{{اللغة|برتغالية}}" in section.partition("\n")[0]:
            for row in extract_page(
                title,
                "==" + section.replace("{{اللغة|برتغالية}}", "{{اللغة|إنجليزية}}", 1),
            ):
                if row["lang_code"] == "en":
                    yield dict(row, lang_code="pt")


def records(key, path):
    with gzip.open(path) if key == "pt" else path.open("rb") as stream:
        for i, line in enumerate(stream, 1):
            if key == "ar":
                if "برتغالية".encode() in line:
                    for row in arabic(*loads(line)):
                        yield i, row
                continue
            if key in ARCHIVES:
                number, line = line.split(b"\t", 1)
                i = int(number)
            row = loads(line)
            if key == "en" and row.get("lang_code") != "en":
                continue
            yield i, row


def normalize_key(text, lang):
    text = normalize("NFC", text.replace("’", "'").strip())
    return re.sub("[ـً-ْٰ]", "", text) if lang == "ar" else text


def extract():
    groups = defaultdict(dict)
    forms = set()
    sources = {}

    def add(a, word, pos, b, meaning, priority):
        name = normalize_key(word, a)
        if (
            not name
            or not meaning
            or re.search(r"https?://|\(file\)|\{\{|\[\[|^Audio\b", meaning, re.I)
        ):
            return
        if name.casefold() == meaning.casefold() and priority == 2:
            return
        data = groups[a, name.lower(), pos, b, name]
        if meaning not in data or priority < data[meaning][0]:
            data[meaning] = (priority, key, number)

    pins = json.loads(Path(__file__).with_name("portuguese_sources.json").read_text())
    for key, path in {
        **SPECIAL,
        **{k: INPUT / f"{k}.filtered" for k in ARCHIVES},
    }.items():
        digest = checksum(path)
        if digest != pins[key]["sha256"]:
            raise ValueError(path)
        sources[key] = pins[key]
        edition = "en" if key == "english-pt" else key
        for number, row in records(key, path):
            lang = row.get("lang_code")
            pos = row.get("pos")
            if pos not in PARTS or lang not in [*PARTNERS, "pt"]:
                continue
            if lang != edition and "pt" not in (lang, edition):
                continue
            word = clean(row.get("word", ""), lang, 100)
            if not word:
                continue
            if key == "english-pt" and pos in {
                "verb",
                "adj",
                "noun",
                "adv",
                "det",
                "pron",
                "num",
            }:
                for form in row.get("forms", []):
                    tags = set(form.get("tags", []))
                    value = normalize_key(form.get("form", ""), "pt").lower()
                    if (
                        value != word.lower()
                        and tags
                        and not tags & EXCLUDE
                        and re.fullmatch(r"[^\W\d_]+(?:-[^\W\d_]+)*", value)
                        and len(value) < 80
                    ):
                        forms.add((value, word.lower(), pos))
            if lang != edition:
                for sense in row.get("senses", []):
                    if (
                        sense.get("form_of")
                        or sense.get("alt_of")
                        or set(sense.get("tags", []))
                        & (EXCLUDE | {"form-of", "alt-of", "no-gloss"})
                    ):
                        continue
                    gloss = clean("; ".join(sense.get("glosses", [])), edition, 300)
                    if gloss:
                        add(lang, word, pos, edition, gloss, 0)
                continue
            for t in row.get("translations", []):
                ref = t.get("lang_code")
                if (
                    ref == lang
                    or ref not in [*PARTNERS, "pt"]
                    or "pt" not in (ref, lang)
                ):
                    continue
                if set(t.get("tags", [])) & EXCLUDE:
                    continue
                value = clean(t.get("word", ""), ref, 80)
                if not value or re.search(r"[,;/()=]", value):
                    continue
                add(lang, word, pos, ref, value, 1)
                if pos in {"noun", "verb", "adj", "adv"} and not re.search(
                    r"[\s,;/()=]", word + value
                ):
                    add(ref, value, pos, lang, word, 2)
        print(key, len(groups), len(forms), flush=True)
    return groups, forms, sources


def build(target):
    if target.exists() or checksum(BASE) != PIN:
        raise ValueError("Use frozen Japanese reader and fresh directory")
    groups, forms, sources = extract()
    target.mkdir(parents=True, exist_ok=False)
    path = target / "definitions.sqlite"
    shutil.copyfile(BASE, path)
    lemma_pos = {(k[1], k[2]) for k in groups if k[0] == "pt"}
    counts = Counter()

    def rows():
        for uid, (a, lemma, pos, b, word) in enumerate(sorted(groups), 3000000):
            values = groups[a, lemma, pos, b, word]
            senses = []
            for gloss in sorted(values, key=values.get):
                priority, source, line = values[gloss]
                if priority == 2 and senses and senses[0]["priority"] != 2:
                    continue
                senses.append(
                    dict(
                        ordinal=len(senses),
                        gloss=gloss,
                        priority=priority,
                        source=source,
                        line=line,
                    )
                )
            counts[a + "-" + b] += 1
            yield a, lemma, pos, b, uid, word, None, json.dumps(
                senses, ensure_ascii=False, separators=(",", ":")
            )

    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA cache_size=-300000")
        if db.execute("pragma user_version").fetchone() != (3,):
            raise ValueError("V3 required")
        with db:
            db.executemany("INSERT INTO dict_entries VALUES (?,?,?,?,?,?,?,?)", rows())
            db.executemany(
                "INSERT INTO dict_form_entries VALUES ('pt',?,?,?,NULL)",
                (f for f in sorted(forms) if f[1:] in lemma_pos),
            )
            db.execute(
                "CREATE TABLE portuguese_sources(source TEXT PRIMARY KEY, provenance TEXT)"
            )
            db.executemany(
                "INSERT INTO portuguese_sources VALUES (?,?)",
                [(k, json.dumps(v)) for k, v in sources.items()],
            )
            for p in PARTNERS:
                if not counts["pt-" + p] or not counts[p + "-pt"]:
                    raise ValueError(p)
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Invalid database")
        n = db.execute(
            "SELECT count(*) FROM dict_form_entries WHERE lang='pt'"
        ).fetchone()[0]
    manifest = dict(
        base=PIN, sha256=checksum(path), entries=dict(counts), forms=n, sources=sources
    )
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(counts, n, flush=True)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
