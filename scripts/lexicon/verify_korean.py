"""Compare dictionary retrieval on identical Korean reader indices, without translation calls."""
import argparse
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from functools import cache
from pathlib import Path

from babeling_nlp import define, korean_lookup
from binaryalign.tokenization.korean import KoreanSurface
from .korean import PARTNERS


def evaluate(db, corpus):
    cur = db.cursor()
    segmenter = KoreanSurface()
    counts = {lang: Counter() for lang in PARTNERS}
    total = sentences = 0

    @cache
    def fetch(form):
        return define.lookup_candidates(cur, form, "ko", 1)

    for line in corpus.read_text().splitlines():
        if not line.startswith("# text = "):
            continue
        sentences += 1
        words, gaps = segmenter.tokenize_with_spaces(line[9:])
        for word, analysis in zip(words, korean_lookup.analyze(words, gaps), strict=True):
            if not re.search("[가-힣]", word):
                continue
            total += 1
            before = {e["gloss_lang"] for e in fetch(word)}
            after = {e["gloss_lang"] for e in korean_lookup.candidates(fetch, word, "ko", analysis.tag)}
            for lang, row in counts.items():
                row["surface"] += lang in before
                row["morphology"] += lang in after
                row["lost"] += lang in before - after
    if not total:
        raise ValueError("No Korean reader words found")
    return dict(sentences=sentences, tokens=total, hits=counts)


def plot(report, path):
    import matplotlib.pyplot as plt
    names = {"en": "English", "de": "German", "es": "Spanish", "fr": "French",
             "it": "Italian", "ar": "Arabic"}
    fig, ax = plt.subplots(figsize=(9.4, 4.35))
    fig.subplots_adjust(left=.14, right=.83, top=.73, bottom=.17)
    total = report["tokens"]
    rows = sorted(report["hits"].items(), key=lambda r: -r[1]["morphology"])
    fig.text(.035, .9, "Korean dictionary coverage by reference language", size=17,
             weight="bold", color="#172c43")
    fig.text(.035, .825, f'{total:,} Hangul-containing tokens in {report["sentences"]:,} Korean PUD sentences   •   Higher is better',
             size=11, color="#47596a")
    ax.set_xlim(0, 100)
    ax.set_ylim(-.6, len(rows)-.4)
    ax.invert_yaxis()
    ax.set_yticks(range(len(rows)), [names[k] for k, _ in rows])
    ax.set_xticks(range(0, 101, 20), [f"{n}%" for n in range(0, 101, 20)])
    ax.grid(axis="x", color="#e6edf2")
    ax.tick_params(length=0, pad=8, labelcolor="#34495e")
    ax.spines[:].set_visible(False)
    for y, (_, row) in enumerate(rows):
        a, b = [100*row[k]/total for k in ("surface", "morphology")]
        ax.plot([a,b], [y,y], color="#b6d8d9", lw=4)
        for v, color in [(a, "#6a7485"), (b, "#007875")]:
            ax.scatter(v,y,s=65,c=color,zorder=3)
        ax.text(102, y, f"{a:.1f}% → {b:.1f}%", va="center", size=10, color="#17354b")
    fig.text(.035, .021, "Surface only", weight="bold", color="#6a7485")
    fig.text(.20, .021, "With morphology", weight="bold", color="#007875")
    fig.text(.405, .021, "A hit means a gloss exists. Sense correctness was not scored.", size=9)
    fig.savefig(path, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("database", "pud", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        report = evaluate(db, args.pud)
    print(report)
    (args.output / "coverage.json").write_text(json.dumps(report, indent=2))
    plot(report, args.output / "coverage.png")
