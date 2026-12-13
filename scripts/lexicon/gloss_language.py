"""Learn edition-specific words locally. Flag conflicting language and raw list syntax."""

import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

TOKEN = re.compile("[a-zà-ÿß]{2,}")
RAW = re.compile(
    r"(?:^|\n)\s*[#*:]|\\[^\\\n]{2,100}\\\s*\n|(?:^|\s)#\*|(?:^|\n)\s*(?:Exemple|Ejemplo|Beispiel|Esempio|Example)\s*:",
    re.I,
)


def senses(db):
    for a, w, p, e, u, raw in db.execute(
        "select lang,lemma,pos,gloss_lang,source_id,senses_json from dict_entries"
    ):
        for s in json.loads(raw):
            yield a, w, p, e, u, s["ordinal"], s["gloss"]


def run(db, out):
    languages = "de en es fr it".split()
    counts = {e: Counter() for e in languages}
    for a, w, p, e, u, o, g in senses(db):
        if a == e:
            counts[e].update(TOKEN.findall(g.lower()))
    totals = {e: c.total() for e, c in counts.items()}
    markers = {}
    for e, c in counts.items():
        for word, n in c.items():
            if n >= 20 and all(
                n / totals[e] > 12 * (counts[k][word] + 1) / totals[k]
                for k in languages
                if k != e
            ):
                markers[word] = e
    with out.open("w") as f:
        for a, w, p, e, u, o, g in senses(db):
            reasons = []
            if RAW.search(g):
                reasons.append("list")
            if g.count(" ") >= 2:
                votes = Counter(
                    markers[t] for t in set(TOKEN.findall(g.lower())) if t in markers
                )
                if votes:
                    k, n = votes.most_common(1)[0]
                    if k != e and n >= 3 and n >= votes[e] * 4:
                        reasons.append("words-" + k)
            if reasons:
                print(
                    json.dumps([a, w, p, e, u, o, g, reasons], ensure_ascii=False),
                    file=f,
                )


if __name__ == "__main__":
    run(
        sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + "?mode=ro", uri=True),
        Path(sys.argv[2]),
    )
