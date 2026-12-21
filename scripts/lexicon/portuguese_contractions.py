"""Add explicit grammar cards to a separate candidate, keeping original entry IDs."""

import json
import sqlite3
import shutil
from contextlib import closing
from .portuguese import PIN, PARTNERS, Path, checksum

# Ordered as o, a, os, as. Glosses describe a grammatical reading, not all homographs.
ARTICLES = ("o", "a", "os", "as")
CONTRACTIONS = {
    "de": ("do", "da", "dos", "das"),
    "em": ("no", "na", "nos", "nas"),
    "a": ("ao", "à", "aos", "às"),
    "por": ("pelo", "pela", "pelos", "pelas"),
}
EXPLANATIONS = {
    "en": (
        "the",
        "of the, from the",
        "in the, on the",
        "to the, at the",
        "by the, through the",
    ),
    "es": (
        "el, la, los, las",
        "del, de la, de los, de las",
        "en el, en la, en los, en las",
        "al, a la, a los, a las",
        "por el, por la, por los, por las",
    ),
    "fr": (
        "le, la, les",
        "du, de la, des",
        "dans le, dans la, dans les",
        "au, à la, aux",
        "par le, par la, par les",
    ),
    "it": (
        "il, la, i, le",
        "del, della, dei, delle",
        "nel, nella, nei, nelle",
        "al, alla, ai, alle",
        "per il, per la, per i, per le",
    ),
    "de": (
        "bestimmter Artikel",
        "von + bestimmter Artikel",
        "in, auf + bestimmter Artikel",
        "zu, an + bestimmter Artikel",
        "durch, von + bestimmter Artikel",
    ),
    "ja": (
        "定冠詞",
        "定冠詞を伴う「～の、～から」",
        "定冠詞を伴う「～に、～で」",
        "定冠詞を伴う「～へ、～に」",
        "定冠詞を伴う「～を通って、～によって」",
    ),
    "ko": (
        "정관사",
        "정관사와 결합한 ‘~의, ~에서부터’",
        "정관사와 결합한 ‘~에, ~에서’",
        "정관사와 결합한 ‘~에, ~에게’",
        "정관사와 결합한 ‘~을 통해, ~에 의해’",
    ),
    "ar": (
        "أداة التعريف",
        "مِنْ مع أداة التعريف، أو للدلالة على الإضافة",
        "في أو على مع أداة التعريف",
        "إلى أو عند مع أداة التعريف",
        "عبر أو بواسطة مع أداة التعريف",
    ),
}


def cards():
    for lang in PARTNERS:
        for i, (prep, forms) in enumerate([("", ARTICLES), *CONTRACTIONS.items()]):
            for j, word in enumerate(forms):
                gloss = EXPLANATIONS[lang][i]
                if lang in {"es", "fr", "it"}:
                    options = gloss.split(", ")
                    gloss = options[min(j, len(options) - 1)]
                if prep:
                    gloss += f" ({prep} + {ARTICLES[j]})"
                yield lang, word, "prep" if prep else "article", gloss


def extend(root):
    source = root / "v1"
    target = root / "v2"
    manifest = json.loads((source / "manifest.json").read_text())
    original = source / "definitions.sqlite"
    if manifest["base"] != PIN or checksum(original) != manifest["sha256"]:
        raise ValueError("Wrong source")
    target.mkdir(exist_ok=False)
    path = target / "definitions.sqlite"
    shutil.copyfile(original, path)
    origin = {
        "sha256": checksum(Path(__file__)),
        "origin": "Babeling AI-authored Portuguese grammar cards, not independently reviewed",
    }
    added = 0
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute(
                "INSERT INTO portuguese_sources VALUES (?,?)",
                ("grammar", json.dumps(origin)),
            )
            for n, (lang, word, pos, gloss) in enumerate(cards()):
                if db.execute(
                    "SELECT 1 FROM dict_entries WHERE lang='pt' AND lemma=? AND gloss_lang=? AND pos IN (?,?) AND spelling=?",
                    (word, lang, pos, "contraction" if pos == "prep" else "det", word),
                ).fetchone():
                    continue
                sense = dict(
                    ordinal=0, gloss=gloss, priority=0, source="grammar", line=n + 1
                )
                db.execute(
                    "INSERT INTO dict_entries VALUES ('pt',?,?,?,?,?,NULL,?)",
                    (
                        word,
                        pos,
                        lang,
                        4000000 + n,
                        word,
                        json.dumps([sense], ensure_ascii=False),
                    ),
                )
                manifest["entries"]["pt-" + lang] += 1
                added += 1
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Invalid SQLite")
    manifest["sources"]["grammar"] = origin
    manifest.update(
        grammar_cards=added, parent=manifest["sha256"], sha256=checksum(path)
    )
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(added, manifest["sha256"])


if __name__ == "__main__":
    extend(Path("work/portuguese-reader"))
