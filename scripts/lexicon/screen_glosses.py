"""Collect broad diagnostic signals, including intentionally low-specificity controls."""

import json
import re
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

from .audit_glosses import flag

WORDS = {
    k: set(v.split())
    for k, v in {
        "en": "the of to and in for is with from this an that used which as by or on are",
        "de": "der die das den dem des ein eine einer einem eines einen ist von mit und oder für sich im als auf zu",
        "fr": "le la les des dans une un du qui est pour par que sur et au aux se avec en ou",
        "it": "il lo la gli delle della del di una che per da con nel nella si in un al alla è dei",
        "es": "el la los las una un del que de en con por para se es como al su sus una entre",
    }.items()
}
PATTERNS = {
    "web": r"https?://|www\.|→(?:ISBN|DOI|OCLC|ISSN)|\bISBN\b|\bdoi:",
    "date": r"^(?:c\.? ?|circa |ca\.? ?)?(?:[1-2]\d{3}|\d{1,3} (?:BC|AD))[,;:] |[.!?]\s+(?:c\.? ?)?[12]\d{3}[:,;] |\b(?:pp?\.|pages?)\s*\d+.{0,20}[:—]",
    "format": r"\{\{|\}\}|\[\[|\]\]|&(?:#\d+|[a-z]{2,8});|<[/!]?[a-z]+(?: [^<>]*?)?>|'''|�|Ã[©¨¼]|â€|\x00|\|\w+\s*=",
    "help": r"\b(?:wiktion\w*|wikt:|wikipedia|wikipédia|template:|modèle:|bitte (?:hilf|ergänzen)|à (?:préciser|vérifier|compléter|traduire|définir)|manquante|mancante|aggiungi\w*|da (?:completare|tradurre|verificare)|sin definición|falta (?:la )?(?:traducción|definición)|definición pendiente|definizione da|bedeutung\w* (?:fehlt|ergänzen)|übersetzung fehlt|definition (?:missing|needed|requested)|rfdef|rfgloss|rfc-sense|please (?:add|check|supply)|needs? (?:a )?(?:definition|translation)|citation needed)\b",
    "placeholder": r"^(?:[\W_]+|xxx+|n/?a|none|null|undefined|unknown|tbd|todo|etc\.?|see also|siehe auch|voir aussi|vedi anche)$|\?\?+",
    "fragment": r"^(?:(?:plural|feminine|masculine|synonym|alternative (?:form|spelling)|past participle|diminutive) of|(?:pluriel|féminin|masculin|synonyme) de|(?:plural|femenino) de|(?:plurale|femminile) di|plural von|siehe|see|voir|vedi|véase)\s*[.:…-]*$",
    "repeat": r"(.{16,100}?)\s*\1",
}
RULES = {k: re.compile(v, re.I) for k, v in PATTERNS.items()}


def signals(g, lang, lemma, edition, examples):
    reason, _ = flag(g)
    if reason:
        yield reason
    for k, pattern in RULES.items():
        if k == "repeat" and len(g) < 32:
            continue
        if pattern.search(g):
            yield k
    if len(g) >= 600:
        yield "long"
    if len(g) > 18 and any(
        g in x and len(g) >= 0.8 * len(x) or len(x) > 24 and x in g for x in examples
    ):
        yield "example"
    lower = g.lower().strip(" .")
    if lang == edition and lower == lemma:
        yield "circular"
    if len(g) > 35 and g.count(" ") >= 6:
        tokens = set(re.findall(r"[a-zà-ÿ]+", lower))
        if len(tokens & WORDS[edition]) <= 1:
            for k, v in WORDS.items():
                if len(tokens & v) >= 4:
                    yield "language-" + k


def scan(args):
    lang, dbpath, out = args
    counts = Counter()
    with (
        closing(sqlite3.connect(dbpath.as_uri() + "?mode=ro", uri=True)) as db,
        (out / (lang + ".jsonl")).open("w") as f,
    ):
        if db.execute("pragma user_version").fetchone()[0] != 3:
            raise ValueError("Expected user_version 3")
        for lemma, pos, ed, uid, raw in db.execute(
            "select lemma,pos,gloss_lang,source_id,senses_json from dict_entries where lang=?",
            (lang,),
        ):
            for s in json.loads(raw):
                counts[ed] += 1
                g = s["gloss"]
                reasons = list(signals(g, lang, lemma, ed, s["examples"]))
                if reasons:
                    print(
                        json.dumps(
                            [lang, lemma, pos, ed, uid, s["ordinal"], g, reasons],
                            ensure_ascii=False,
                        ),
                        file=f,
                    )
    (out / (lang + ".json")).write_text(json.dumps(counts))


if __name__ == "__main__":
    dbpath, out = map(lambda s: Path(s).resolve(), sys.argv[1:])
    out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(scan, [(l, dbpath, out) for l in WORDS]))
