"""Compile a bounded, auditable lookup index. No changes to the input shards."""

import sqlite3
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import groupby
from operator import itemgetter
from pathlib import Path

from .evidence import LANGS, configure, dump

LABELS = {
    "inv",
    "inusité",
    "f same meaning",
    "(nosostros-as)",
    "(usted)",
    "féminin",
    "masculin",
    "singular",
    "plural",
    "hilfsverb",
}
SCHEMA = """
CREATE TABLE links(form TEXT,lemma TEXT,pos TEXT,ipa TEXT,source_id INTEGER,slot INTEGER,via TEXT,
 PRIMARY KEY(form,lemma,pos)) WITHOUT ROWID;
"""


# Personal pronoun tables often give the complete paradigm for every headword.
# Only infer an inflection when the person matches; explicit independent claims
# remain available unless the surface is itself a nominative pronoun.
PERSONAL = {
    "ich": set(),
    "du": set(),
    "er": set(),
    "wir": set(),
    "sie": set(),
    "es": set(),
    "ihr": {"sie"},
    "mich": {"ich"},
    "mir": {"ich"},
    "dich": {"du"},
    "dir": {"du"},
    "ihm": {"er", "es"},
    "ihn": {"er"},
    "ihnen": {"sie"},
    "uns": {"wir"},
    "euch": {"ihr"},
    "sein": {"er", "es"},
    "meiner": {"ich"},
    "deiner": {"du"},
    "ihrer": {"sie"},
}


def compatible(lang, form, lemma, pos, kind, known):
    if kind not in ("explicit", "foreign check", "table", "variant"):
        return kind
    if (
        "{{" in form
        or "}}" in form
        or form in LABELS
        or form.startswith("(")
        and form.endswith(")")
    ):
        return "label"
    if (
        lang == "de"
        and pos in ("pron", "det")
        and form in PERSONAL
        and lemma not in PERSONAL[form]
    ):
        return "person mismatch"
    if lang == "fr" and pos == "pron" and "personne du " in lemma:
        return "grammar label"
    if kind in ("table", "variant"):
        if lang == "de":
            if "—" in form or form in ("déclinaison", "indéclinable"):
                return "label"
            if pos in ("noun", "name") and form in (
                "keine",
                "keinen",
                "keiner",
                "keinem",
                "kein",
                "keines",
            ):
                return "article"
        if (
            lang == "fr"
            and form in ("ayant", "étant")
            and lemma not in ("avoir", "être", "estre")
        ):
            return "auxiliary"
        if form == "-s" or "(coniugazione)" in form:
            return "template"
        if (
            " " in lemma
            and " " not in form
            and (form in lemma.split() or len(form) < 3)
        ):
            return "fragment"
        if kind == "variant" and form in known and form.strip("’'") == form:
            return "alias only"
        if lang == "en" and form in ("i", "they", "we", "you") and pos != "pron":
            return "subject"
        if (
            lang == "en"
            and form in ("better", "best")
            and pos in ("adv", "adj")
            and lemma not in ("well", "good")
        ):
            return "degree"
    # Italian-edition form_of records for foreign words sometimes contain
    # translated sentences. Require independent evidence (handled separately
    # by the other claims for the same pair) even when the strings collide.
    if kind == "foreign check":
        return "translation risk"
    return None


def follow(lang, form, middle, pos, paths):
    # Only bridge one missing intermediate with one unambiguous target.
    # Adjectivally declined German participles may lead to verbs.
    matches = set()
    for target, next_pos in paths(middle):
        if target in (form, middle):
            continue
        if pos == next_pos or (
            lang == "de"
            and pos == "adj"
            and next_pos == "verb"
            and middle.endswith(("end", "t", "en"))
        ):
            matches.add(target)
    return matches.pop() if len(matches) == 1 else None


def resolve(args):
    lang, src, dest = args
    path = dest / (lang + ".partial")
    path.touch(exist_ok=False)
    db = sqlite3.connect(path)
    configure(db)
    db.executescript(SCHEMA)
    inp = sqlite3.connect(
        (src / (lang + ".sqlite")).resolve().as_uri() + "?immutable=1", uri=True
    )
    inp.execute("pragma cache_size=-900000")
    known = {x for (x,) in inp.execute("select distinct lemma from entries")}

    @lru_cache(maxsize=60000)
    def paths(middle):
        return [
            (t, p)
            for t, p in inp.execute(
                "select lemma,pos from dict_relations where form=? and kind='explicit'",
                (middle,),
            )
            if t in known and not compatible(lang, middle, t, p, "explicit", known)
        ]

    stats = Counter()
    batch = []
    rows = inp.execute(
        "select form,lemma,pos,kind,source_id,slot,ipa from dict_relations order by form,lemma"
    )
    for (form, lemma), group in groupby(rows, itemgetter(0, 1)):
        best = {}
        for _, _, pos, kind, uid, slot, ipa in group:
            reason = compatible(lang, form, lemma, pos, kind, known)
            if reason:
                stats[reason] += 1
                continue
            target = lemma
            if lemma not in known:
                target = (
                    follow(lang, form, lemma, pos, paths)
                    if kind == "explicit"
                    else None
                )
                if not target:
                    stats["unresolved"] += 1
                    continue
            rank = (not ipa, kind != "explicit", uid, slot)
            if pos not in best or rank < best[pos][0]:
                best[pos] = (
                    rank,
                    (
                        form,
                        target,
                        pos,
                        ipa,
                        uid,
                        slot,
                        lemma if lemma != target else None,
                    ),
                )
        batch.extend(row for _, row in best.values())
        if len(batch) >= 25000:
            insert(db, batch)
    insert(db, batch)
    stats["links"] = db.execute("select count(*) from links").fetchone()[0]
    stats["chain"] = db.execute(
        "select count(*) from links where via is not null"
    ).fetchone()[0]
    db.close()
    inp.close()
    path.rename(dest / (lang + ".sqlite"))
    (dest / (lang + ".json")).write_text(dump(stats))
    print(lang, stats, flush=True)


def insert(db, batch):
    db.executemany(
        """INSERT INTO links VALUES(?,?,?,?,?,?,?)
    ON CONFLICT(form,lemma,pos) DO UPDATE SET ipa=excluded.ipa,source_id=excluded.source_id,
    slot=excluded.slot,via=excluded.via WHERE links.via IS NOT NULL AND excluded.via IS NULL""",
        batch,
    )
    db.commit()
    batch.clear()


def resolve_all(root, dest):
    dest.mkdir(exist_ok=False)
    with ProcessPoolExecutor(max_workers=5) as pool:
        list(pool.map(resolve, [(l, root, dest) for l in LANGS]))


if __name__ == "__main__":
    import sys

    resolve_all(*map(Path, sys.argv[1:]))
