"""Local catalog vocabulary. Keep word counts, never send passages to enrichment."""
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
import sys
from unicodedata import normalize

WORDS = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*")


def scan(root, out):
    out.mkdir(exist_ok=False, parents=True)
    shelf = {r["ID"] for r in csv.DictReader((root/"outputs/core-shelf/roster.csv").open(encoding="utf-8-sig"))}
    plans = json.loads((root/"work/content-live/plans.json").read_text())
    edits = defaultdict(list)
    with (root/"outputs/modern-editions/preflight/mapping.csv").open() as f:
        for row in csv.DictReader(f):
            if row["status"] == "visible":
                key = row["book"], int(row["audit_page"]), row["language"], int(row["paragraph"])
                edits[key].append((int(row["codepoint_in_paragraph"]), row["old"], row["new"]))
    seen = set()
    counts = defaultdict(Counter)
    context = defaultdict(dict)
    excluded = []
    with gzip.open(root/"outputs/content-audit/blocks.gz","rt") as f:
        for line in f:
            book, page, lang, parts = json.loads(line)
            if book not in shelf or page in plans[book]["skip"]:
                continue
            key = book, page, lang
            if key in seen:
                raise ValueError(key)
            seen.add(key)
            size, hidden = plans[book]["hide"].get(str(page), (len(parts), []))
            if size != len(parts):
                excluded.append(key)
                continue
            for j,(pid,_,_,text) in enumerate(parts):
                if j in hidden:
                    continue
                for offset, old, new in sorted(edits.get((*key, pid), []), reverse=True):
                    if text[offset:offset+len(old)] == old:
                        text = text[:offset]+new+text[offset+len(old):]
                words = WORDS.findall(normalize("NFC", text.replace("’","'")))
                counts[lang,book].update(words)
                samples = context[lang]
                for i, word in enumerate(words):
                    if word not in samples:
                        start = max(i-3,0)
                        samples[word] = [words[start:i+4],i-start]
    (out/"excluded.json").write_text(json.dumps(excluded))
    for lang in sorted({l for l,b in counts}):
        books = {b:c for (l,b),c in counts.items() if l==lang}
        if books.keys()!=shelf:
            raise ValueError(shelf-books.keys())
        with gzip.open(out/(lang+".samples.gz"),"wt",compresslevel=1) as f:
            json.dump(context[lang],f,ensure_ascii=False)
        print(lang,len(books),sum(sum(c.values()) for c in books.values()),flush=True)
        with gzip.open(out/(lang+".json.gz"),"wt",compresslevel=1) as f:
            json.dump(books,f,ensure_ascii=False)


if __name__=="__main__":
    scan(Path("."),Path(sys.argv[1]))
