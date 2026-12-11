"""Run from the repository root with PyICU and the project's spaCy models."""
import csv
import json
import random
import re
from collections import Counter, defaultdict
from itertools import accumulate
from pathlib import Path

import icu

OUT = Path(__file__).resolve().parent
RELEASE = Path("work/catalog-parser-backfill-v2/production-staging/release-selection.json")
LANGS = ("de", "en", "es", "fr", "it")
BREAKERS = {lang: icu.BreakIterator.createSentenceInstance(icu.Locale(lang + "@ss=standard")) for lang in LANGS}


def compact(s):
    return "".join(s.split())


def cuts(parts):
    return set(list(accumulate(len(compact(s)) for s in parts))[:-1])


def icu_parts(text, lang):
    value = icu.UnicodeString(text)
    engine = BREAKERS[lang]
    engine.setText(value)
    start = 0
    for end in engine:
        part = str(value[start:end])
        if part.strip():
            yield part
        start = end


def read(path):
    return json.loads(path.read_text())


def scan():
    totals = Counter()
    by_lang = defaultdict(Counter)
    samples = defaultdict(list)
    affected_books = set()
    affected_pages = set()
    for book in read(RELEASE):
        root = Path(book["bundle"])
        lang = book["source"]
        stats = by_lang[lang]
        stats["books"] += 1
        for layout in read(root / "layout.json")["pages"]:
            blocks = [b["text"] for b in layout["blocks"] if b["type"] == "text" and b["text"].strip()]
            # Match saved paragraph text to the exact non-whitespace character
            # sequence in the immutable source layout, keeping book order.
            raw = "\n\n".join(blocks)
            flat = compact(raw)
            positions = [i for i, c in enumerate(raw) if not c.isspace()]
            cursor = 0
            block_ends = cuts(blocks)
            for page in layout["catalog_pages"]:
                stats["pages"] += 1
                doc = read(root / "pages" / f"{page:05}" / (lang + ".json"))
                for par in doc["paragraphs"]:
                    parts = [s["target"] for s in par["sentences"]]
                    line = "".join(map(compact, parts))
                    index = flat.find(line, cursor) if line else -1
                    if index < 0:
                        stats["unmatched"] += 1
                        continue
                    cursor = index + len(line)
                    if any(index < stop < cursor for stop in block_ends):
                        stats["cross_block"] += 1
                        continue
                    text = raw[positions[index]:positions[cursor-1]+1]
                    baseline = cuts(parts)
                    proposed = cuts(icu_parts(text, lang))
                    semis = {i for i in baseline if i > 0 and line[i-1] == ";"}
                    if semis:
                        affected_books.add(book["id"])
                        affected_pages.add((book["id"],page))
                        stats["affected_paragraphs"] += 1
                    for i in semis:
                        gap = raw[positions[index+i-1]+1:positions[index+i]]
                        if "\n" in gap or "\r" in gap:
                            stats["semicolon_at_line_break"] += 1
                    stats["paragraphs"] += 1
                    stats["baseline"] += len(baseline)
                    stats["removed"] += len(baseline - proposed)
                    stats["added"] += len(proposed - baseline)
                    stats["semis"] += len(semis)
                    stats["icu_kept_semis"] += len(semis & proposed)
                    for where in sorted((baseline ^ proposed) | semis):
                        kind = "semicolon" if where in semis else ("add" if where in proposed else "remove")
                        offset = positions[index + where]
                        row = [lang, kind, book["id"], page, par["par_id"], where,
                               raw[max(positions[index], offset-95):offset].replace("\n","↵"),
                               raw[offset:min(positions[cursor-1]+1, offset+95)].replace("\n","↵")]
                        samples[lang, kind].append(row)
    for stats in by_lang.values():
        totals.update(stats)
    totals.update(affected_books=len(affected_books), affected_pages=len(affected_pages))
    print(icu.ICU_VERSION, dict(totals))
    (OUT / "coverage.json").write_text(json.dumps({"icu": icu.ICU_VERSION, "total": totals, "languages": by_lang}, indent=2))
    rng = random.Random(20261210)
    with (OUT / "review-sample.tsv").open("w") as fp:
        writer = csv.writer(fp, delimiter="\t")
        writer.writerow(["language","type","book","page","paragraph","offset","left","right"])
        for key in sorted(samples):
            writer.writerows(rng.sample(samples[key],min(5,len(samples[key]))))


if __name__ == "__main__":
    scan()
