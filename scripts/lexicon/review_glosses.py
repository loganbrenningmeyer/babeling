"""Review decisions for the pinned build. Never change a published dictionary."""

import gzip
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from .audit_glosses import flag
from .policy import cleaned_gloss

BUILD = "82bfc4e85c3c1db478d9b4de4a43d6f78329a501d6ec427cade9da413a948b12"
# Exact reviewed English-edition strings. Retain valid borrowings and proper names.
FRENCH = {
    "tailard": "personne anglaise (péjoratif) (obsolète)",
    "prépa": "Classe préparatoire aux grandes écoles",
    "wi": "oui",
    "we": "ouais",
    "aj": "auberge de jeunesse",
    "alp": "à la prochaine",
    "clc": "casser les couilles",
    "ptn": "putain",
    "c'que": "ce que",
    "c'qui": "ce qui",
}
OTHER = {
    "dees": {"acker"},
    "deen": {"paramedicalisierung", "paramedikalisierung"},
    "ende": {"gripe"},
    "enfr": {"improved", "tooting", "semester", "rep.", "égyptiennerie"},
    "esfr": {"lexicografía"},
    "eses": {"montañas de los gigantes"},
    "esen": {"tembleque"},
    "frit": {"khammès"},
    "itfr": {"stazzona", "volere", "pls"},
}
IT_EXCEPT = set(
    "amativo avi cad cento fci graduare hf innocuamente instancabilmente invasione lf lividamente mf nas neet os stressante trialware vlf".split()
)
EN_IT = set(
    "filaria innocente intense invasive inventive inverse macrodontia macroglossia malanga media mediocre mercantile mina nominative pinta progressive reclamo sai salmi scorzonera seta stretto".split()
)
CLEAN = "Source markup"
QUOTE = "Citation or example"
LANG = "Wrong language"
META = "Editorial or missing"
RAW = "Inflection dump"


def decide(a, w, p, e, g, r):
    pair = a + e
    if "following" in r:
        return QUOTE
    if re.search(
        r" — \(.*(?:\d{4}|[Ss]ite |Wikipédia|page \d|Chapitre |www\.|https?://)", g
    ):
        return QUOTE
    if (
        "cita requerida" in g
        or "definición imprecisa" in g
        or "page de discussion" in g
    ):
        return META
    if pair == "fren" and FRENCH.get(w) == g:
        return (
            LANG if w in {"tailard", "prépa", "wi", "we"} else "Untranslated expansion"
        )
    if w in OTHER.get(pair, set()) and any(
        x.startswith(("words-", "halves-", "language-")) for x in r
    ):
        return LANG
    if pair == "itit" and "eld-en" in r and len(g.split()) >= 3 and w not in IT_EXCEPT:
        return LANG
    if "words-en" in r and (
        pair == "esit" or pair == "enit" and w in EN_IT or pair == "itit"
    ):
        return LANG
    if pair == "defr" and "déclinaison" in g and "\n#" in g:
        return RAW
    if (
        re.search(
            r"^Audio\b.*\(file\)|^Template:|^Ähnliche Wörter|^Alle weiteren Informationen|^====|^Wikipedia-Artikel|^please add the meanings|\[Alt: Icône\]|Étymologie manquante|\b(?:sens|définition) à (?:vérifier|préciser)|^plurale di$|^:\s*Modèle:",
            g,
            re.I,
        )
        or "editor notice" in r
    ):
        return META
    if re.fullmatch(r"[.,;:…?*'\"]+", g) and not w.startswith("⠘"):
        return META
    if (
        "dated quotation" in r
        or "citation at start" in r
        or re.search(
            r"^\d{4} (January|February|March|April|May|June|July|August|September|October|November|December)\b|\n\d{4}, |#\*| — \([^)]{4,}\d{4}",
            g,
        )
    ):
        return QUOTE
    if (
        pair == "enen"
        and w in {"with both hands", "wind one's neck in"}
        and ("date" in r or "list" in r)
    ):
        return QUOTE
    if pair == "fren" and w in {"aveindzu", "manhattanisation"} and "words-fr" in r:
        return QUOTE
    if re.search(
        r"^\S{0,40}\\[^\\]{1,70}\\|\\Prononciation \?\\|(?:^|\n):\*|\|nombre3=|^# Hecuba|\{\{|\}\}",
        g,
    ):
        return CLEAN
    if "format" in r and (
        e != "en"
        and w
        not in {
            "o. ä.",
            "oberlänge",
            "unterlänge",
            "rouge de méthyle",
            "référence de caractère",
            "érasure",
        }
        or w
        in {
            "bettern't",
            "ally",
            "draufschlagen",
            "coston light",
            "elohim",
            "lullubi",
            "netcast",
            "pendice",
            "transient",
            "unresistance",
            "bosníaco",
        }
    ):
        return CLEAN
    if re.search(r"https?://|\[https?: /www\.", g) and w not in {
        "naked domain",
        "magic link",
    }:
        return "Embedded URL"
    if "^([" in g:
        return "Footnote marker"
    return None


def run(root, work, out):
    if (
        hashlib.file_digest(
            (root / "definitions.sqlite").open("rb"), "sha256"
        ).hexdigest()
        != BUILD
    ):
        raise ValueError("These review decisions apply to the audited build only")
    stats = json.loads((work / "eld.ndjson.json").read_text())
    for a in ("en", "fr", "it", "es", "de"):
        for e, n in json.loads((work / (a + ".json")).read_text()).items():
            assert stats["counts"][a + e]["total"] == n
    records = {}
    for path in [
        work / (l + ".jsonl")
        for l in (
            "de",
            "en",
            "es",
            "fr",
            "it",
            "words",
            "zfocus",
            "zzextra",
            "zzznotes",
        )
    ] + [work / "eld.ndjson"]:
        for line in path.open():
            a, w, p, e, u, o, g, r = json.loads(line)
            key = (a, w, p, e, u, o)
            if key in records:
                assert g == records[key][0]
                records[key][1].update(r)
            else:
                records[key] = g, set(r)
    out.mkdir(exist_ok=True, parents=True)
    dbs = {
        a: sqlite3.connect(
            (root / "evidence" / (a + ".sqlite")).resolve().as_uri() + "?mode=ro",
            uri=True,
        )
        for a in ("de", "en", "es", "fr", "it")
    }
    decisions = []
    with gzip.open(out / "signals.jsonl.gz", "wt") as f:
        for (a, w, p, e, u, o), (g, r) in sorted(records.items()):
            reason = decide(a, w, p, e, g, r)
            print(
                json.dumps(
                    [a, w, p, e, u, o, g, sorted(r), reason], ensure_ascii=False
                ),
                file=f,
            )
            if not reason:
                continue
            ed, line, lemma, pos, spelling, raw = (
                dbs[a]
                .execute(
                    "select edition,line,lemma,pos,spelling,senses from dict_evidence where id=?",
                    (u,),
                )
                .fetchone()
            )
            path = json.loads(raw)[o]["glosses"]
            assert (ed, lemma, pos, cleaned_gloss(path[-1])) == (e, w, p, g)
            decisions.append(
                dict(
                    lang=a,
                    lemma=w,
                    spelling=spelling,
                    pos=p,
                    gloss_lang=e,
                    source_id=u,
                    ordinal=o,
                    gloss=g,
                    reason=reason,
                    signals=sorted(r),
                    line=line,
                    path=path,
                    candidate=flag(g)[1],
                )
            )
    stats.update(
        build=BUILD,
        signals=len(records),
        issues=len(decisions),
        by_reason=Counter(x["reason"] for x in decisions),
    )
    (out / "summary.json").write_text(json.dumps(stats, indent=2))
    with (out / "review.jsonl").open("w") as f:
        for row in decisions:
            print(json.dumps(row, ensure_ascii=False), file=f)
    print(stats["by_reason"], len(records), len(decisions))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
