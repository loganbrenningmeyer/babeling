"""Look for short French text inside English glosses and additional raw source artifacts."""

import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from .gloss_language import TOKEN, senses

EXTRA = re.compile(
    r"\bAudio\b.{0,80}\(file\)|^\d{4} (?:January|February|March|April|May|June|July|August|September|October|November|December)\b|(?:^|\n)\d{4}, |^={2,}|(?:Étymologie|Traduction|Définition) (?:manquante|incomplète)|cliquant ici|\bprononciation \?|\b(?:modèle|catégorie|fichier|category|file):\S|(?:^|\s)\[\w+\|\w+|#\*:|\(please add|\b(?:traduction|sens|définition) à (?:vérifier|préciser)|\b(?:add here|insert here|please help|todo:|rfex|rfquote)\b",
    re.I,
)
EXCLUDE = re.compile(
    r"\b(?:alternative|spelling|variant|form of|plural of|synonym of|acronym|initialism|abbreviation|diminutive|participle|surname|commune|given name|toponym|department|village|city|town|municipality|river|capital|region|prefecture|place name|contraction|ellipsis of|misspelling|obsolete form|feminine of|masculine of|pronunciation of)\b",
    re.I,
)


def run(db, out):
    freq = {"fr": Counter(), "en": Counter()}
    for a, w, p, e, u, o, g in senses(db):
        if a == e and a in freq:
            freq[e].update(TOKEN.findall(g.lower()))
            freq[e][w] += 1
    fr, en = freq["fr"], freq["en"]
    with out.open("w") as f:
        for a, w, p, e, u, o, g in senses(db):
            reasons = []
            if EXTRA.search(g):
                reasons.append("source")
            if a == "fr" and e == "en" and not EXCLUDE.search(g):
                tokens = set(TOKEN.findall(g.lower()))
                native = [t for t in tokens if fr[t] >= 4 and fr[t] > 20 * en[t]]
                if native and len(native) >= len(tokens) * 0.6:
                    reasons.append("fr-focus")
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
