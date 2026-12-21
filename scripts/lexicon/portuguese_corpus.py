"""Freeze reader token and tag counts, independent of any dictionary release."""

from collections import Counter
from pathlib import Path
import json
import re
from api.services.segmenter import get_segmenter
from babeling_nlp.preview_ranking import tag
from .stage import checksum

ROOT = Path("outputs/alignment-expansion")
OUT = Path("work/portuguese-input")
PARTNERS = "en es fr de it ja ko ar".split()


def cache(name, lang, path, texts):
    seg = get_segmenter(lang)
    counts = Counter()
    for text in texts:
        words, gaps = seg.tokenize_with_spaces(text)
        tags = tag(lang, words, gaps)
        for word, analysis in zip(words, tags, strict=True):
            if any(c.isalpha() for c in word):
                counts[(word, *analysis)] += 1
    print(name, len(texts), counts.total(), flush=True)
    (OUT / f"tokens-{name}.json").write_text(
        json.dumps(
            dict(
                source=str(path),
                sha256=checksum(path),
                units=len(texts),
                counts=[[*k, n] for k, n in counts.items()],
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    for lang in ["pt", *PARTNERS]:
        path = ROOT / ("portuguese/pt.txt" if lang == "pt" else f"pud/{lang}.txt")
        lines = re.findall("^# text = (.+)$", path.read_text(), re.M)
        assert len(lines) == 1000
        cache(lang, lang, path, lines)
    path = OUT / "dom.txt"
    body = path.read_text().split("\nI\n\nDo titulo.", 1)[1].split("\nFIM\n", 1)[0]
    cache(
        "dom",
        "pt",
        path,
        [p.replace("\n", " ") for p in re.split(r"\n{2,}", body.strip()) if p.strip()],
    )
