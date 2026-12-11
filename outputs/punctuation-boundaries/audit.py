"""Run from the repo root with python3. Inspect saved boundaries against EPUB characters."""
import csv
import random
import json
import re
from collections import Counter
from itertools import accumulate
from pathlib import Path

OUT = Path(__file__).resolve().parent
RELEASE = Path("work/catalog-parser-backfill-v2/production-staging/release-selection.json")
ELLIPSIS = r"(?:\.{3,}|…+)"
HYPHENS = "-‐‑"
DASHES = "—–"


def classify(left, gap, right):
    if left[-1] in ":,;":
        mark = {":": "colon", ",": "comma", ";": "semicolon"}[left[-1]]
        return mark, "lowercase" if right[0].islower() else "other"
    if left[-1] in ".…" and right[0] in ".…" and re.search(r"[.…](?:\s*[.…])+", left[-5:] + gap + right[:5]):
        return "dot run interior", "touching" if not gap else "spaced"
    # Detect both edges of word…word, plus cases with spacing at either edge.
    for side in ("after", "before"):
        m = re.search(ELLIPSIS + "$", left) if side == "after" else re.match(ELLIPSIS, right)
        if not m:
            continue
        a = left[:m.start()] if side == "after" else left + gap
        b = gap + right if side == "after" else right[m.end():]
        tight = bool(a and b and a[-1].isalpha() and b[0].isalpha())
        form = ("tight lowercase" if b[0].islower() else "tight uppercase") if tight else "other spacing or punctuation"
        return "ellipsis " + side, form
    for marks, name in [(HYPHENS, "hyphen"), (DASHES, "dash"), ("'’", "apostrophe or quote")]:
        if left[-1] in marks or right[0] in marks:
            tight = (not gap and ((left[-1] in marks and left[-2:-1].isalpha() and right[0].isalpha())
                     or (right[0] in marks and left[-1].isalpha() and right[1:2].isalpha())))
            return name, "between touching letters" if tight else "other"
    return None


def compact(s):
    return "".join(s.split())


def main():
    counts = Counter()
    examples = {}
    rng = random.Random(291)
    with (OUT / "candidates.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow("mark detail lang book page paragraph left_id left gap right".split())
        for book in json.loads(RELEASE.read_text()):
            counts["books"] += 1
            root = Path(book["bundle"])
            for lp in json.loads((root / "layout.json").read_text())["pages"]:
                blocks = [b["text"] for b in lp["blocks"] if b["type"] == "text" and b["text"].strip()]
                raw = "\n\n".join(blocks)
                flat = compact(raw)
                ends = list(accumulate(len(compact(b)) for b in blocks))[:-1]
                pos = [i for i,c in enumerate(raw) if not c.isspace()]
                cursor = 0
                for page in lp["catalog_pages"]:
                    counts["pages"] += 1
                    payload = json.loads((root / "pages" / f"{page:05}" / (book["source"] + ".json")).read_text())
                    for par in payload["paragraphs"]:
                        slots = par["sentences"]
                        chunks = [compact(s["target"]) for s in slots]
                        joined = "".join(chunks)
                        start = flat.find(joined, cursor)
                        assert joined and start >= cursor
                        cursor = start + len(joined)
                        assert not any(start < end < cursor for end in ends)
                        source = raw[pos[start]:pos[cursor-1]+1]
                        for match in re.finditer(r"(?<=[^\W\d_])(?:\.{3,}|…+)(?=[^\W\d_])", source):
                            counts["tight_ellipsis_occurrences"] += 1
                            if source[match.end()].isupper():
                                counts["tight_ellipsis_uppercase"] += 1
                            if len(examples.setdefault("tight ellipses", [])) < 12 or rng.random() < .02:
                                examples["tight ellipses"].append([book["id"],page,source[max(0,match.start()-45):match.end()+45]])
                        for slot, offset in zip(slots[:-1], accumulate(map(len,chunks))):
                            counts["boundaries"] += 1
                            i = start + offset
                            left = raw[pos[start]:pos[i-1]+1]
                            gap = raw[pos[i-1]+1:pos[i]]
                            right = raw[pos[i]:pos[cursor-1]+1]
                            key = classify(left,gap,right)
                            if key and key[0] == "dot run interior":
                                left_dots = re.search(r"(?:[.…]\s*)+$",left)
                                right_dots = re.match(r"(?:[.…]\s*)+",right)
                                n = len(compact(left_dots[0] + right_dots[0]))
                                if n == 3:
                                    counts["internal_boundaries_in_three_dot_runs"] += 1
                                    if left_dots.start() and right_dots.end() < len(right) and right[right_dots.end()].islower():
                                        counts["three_dot_run_then_lowercase"] += 1
                            if key and key[0] == "colon":
                                if slot["target"][:-1].strip().isupper():
                                    counts["colon_after_uppercase_slot"] += 1
                                if right[0] in '«“„"—–»':
                                    counts["colon_before_quote_or_dash"] += 1
                            if key:
                                w.writerow([*key,book["source"],book["id"],page,par["par_id"],slot["sent_id"],
                                            left[-110:],repr(gap),right[:110]])
    (OUT / "coverage.json").write_text(json.dumps(dict(counts),indent=2))
    (OUT / "tight-ellipses.json").write_text(json.dumps(examples,ensure_ascii=False,indent=2))
    print(dict(counts))


if __name__ == "__main__":
    main()
