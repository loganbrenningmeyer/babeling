"""Run from outputs/instant-dictionary with Babeling's Python environment."""

import collections, csv, functools, json, pickle, random, re, sqlite3
from sample import pages, key, work
from babeling_nlp import define
from pathlib import Path

db = sqlite3.connect(
    Path("../../work/lexicon-v3-final/definitions.sqlite").resolve().as_uri()
    + "?mode=ro",
    uri=True,
)
cache = functools.lru_cache
POS = dict(
    NOUN=("noun",),
    PROPN=("name",),
    VERB=("verb", "participle"),
    AUX=("verb",),
    ADJ=("adj", "participle"),
    ADV=("adv",),
    DET=("article", "det"),
    PRON=("pron",),
    ADP=("prep", "postp"),
    CCONJ=("conj",),
    SCONJ=("conj",),
    INTJ=("intj",),
    PART=("particle", "adv"),
    NUM=("num",),
)


def norm(s):
    return s.lower().strip().replace("’", "'").rstrip(".")


@cache(30000)
def terms(g):
    out = set()
    for part in re.split(r"[,;/]", g):
        t = norm(re.sub(r"\([^()]*\)", "", part))
        if t.startswith("to "):
            t = t[3:]
        if t.isalpha():
            out.add(t)
    return out


@cache(90000)
def fetch(lang, w):
    cur = db.cursor()
    forms = collections.defaultdict(set)
    for target, pos in cur.execute(
        "select lemma,pos from dict_form_entries where lang=? and form=?", (lang, w)
    ):
        forms[target].add(pos)
    rows = cur.execute(
        f"select lemma,spelling,pos,gloss_lang,senses_json from dict_entries where lang=? and lemma in ({','.join('?' for _ in range(1 + len(forms)))})",
        (lang, w, *forms),
    ).fetchall()
    originals = []
    group = collections.defaultdict(list)
    for l, s, p, ed, raw in rows:
        senses = json.loads(raw)
        originals.append(
            dict(lemma=l, pos=p, gloss_lang=ed, glosses=[x["gloss"] for x in senses])
        )
        if l != w and p not in forms[l]:
            continue
        for x in senses:
            group[ed].append((l, s, p, x["gloss"]))
    return originals, group


def unique(c):
    if not c:
        return None
    if len({norm(x[3]) for x in c}) == 1:
        return c[0]
    return None


@cache(150000)
def candidates(lang, ref, word, pos, lemma):
    w = word.lower()
    raw, groups = fetch(lang, w)
    base = (define.dictionary_preview(raw, ref) or {}).get("gloss")
    # Preserve sentence-initial lower-case readings. Ignore mismatched case for direct lowercase words.
    r = list(
        dict.fromkeys(
            x
            for x in groups.get(ref, ())
            if x[0] != w or x[1] == word or word != w or lang == "de"
        )
    )
    ret = unique(r)
    filtered = [x for x in r if x[2] in POS.get(pos, ())]
    same = [x for x in filtered if x[0] == lemma]
    posonly = unique(filtered)
    if same:
        filtered = same
    return bool(base), ret, posonly, unique(filtered), filtered


@cache(150000)
def match(lang, ref, word, pos, lemma, target, root):
    choices = candidates(lang, ref, word, pos, lemma)[4]
    matches = [x for x in choices if terms(x[3]).intersection((target, root))]
    return unique(matches)


def context(block, i):
    return " ".join(
        ("[" + x + "]" if j == i else x)
        for j, x in enumerate(block["words"])
        if abs(i - j) <= 8 and block["sentIds"][i] == block["sentIds"][j]
    )


def keep(pool, group, row, k):
    samples = pool[group]
    count[group] += 1
    if len(samples) < k:
        samples.append(row())
    else:
        j = (separate if group == "safe" else rng).randrange(count[group])
        if j < k:
            samples[j] = row()


if __name__ == "__main__":
    tags = {
        l: pickle.loads((work / (l + ".pickle")).read_bytes())
        for l in "en fr de es it".split()
    }
    stats = collections.defaultdict(collections.Counter)
    buckets = collections.defaultdict(collections.Counter)
    audit = collections.defaultdict(list)
    count = collections.Counter()
    rng = random.Random(871)
    separate = random.Random(976)
    for page, (book, file, a) in enumerate(pages()):
        if page % 100 == 0:
            print(page, flush=True)
        for pair, v in a.items():
            if not v:
                continue
            for reverse in [False, True]:
                lang, ref = pair.split("-")[:: (-1 if reverse else 1)]
                x, y = (v["tgt"], v["src"]) if reverse else (v["src"], v["tgt"])
                xy, yx = (
                    v["align"][k]
                    for k in (
                        ["tgtToSrc", "srcToTgt"]
                        if reverse
                        else ["srcToTgt", "tgtToSrc"]
                    )
                )
                tx, ty = tags[lang][key(x)], tags[ref][key(y)]
                direction = lang + "-" + ref
                stat = stats[direction]
                for i, w in enumerate(x["words"]):
                    if not any(c.isalpha() for c in w):
                        continue
                    pos, lemma = tx[i]
                    ans = candidates(lang, ref, w, pos, lemma)
                    base, ret, post, tagged, choices = ans
                    ids = xy.get(str(i), [])
                    j = ids[0] if ids else None
                    single = len(ids) == 1 and yx.get(str(j)) == [i]
                    aligned = (
                        match(
                            lang,
                            ref,
                            w,
                            pos,
                            lemma,
                            norm(y["words"][j]),
                            norm(ty[j][1]),
                        )
                        if single
                        else None
                    )
                    full = tagged or aligned
                    content = pos in ("NOUN", "ADJ", "ADV", "VERB")
                    guarded = (
                        aligned
                        if aligned
                        and content
                        and ty[j][0] in ("NOUN", "ADJ", "ADV", "VERB")
                        and not w.endswith(("'", "’"))
                        else None
                    )
                    # Require a whole, unqualified translation and matching content POS.
                    # Reject compounds and other plausible readings that mention the same target.
                    safe = None
                    if (
                        guarded
                        and pos == ty[j][0]
                        and len(w) > 1
                        and (i == 0 or x["words"][i - 1] not in ("-", "–"))
                        and (i + 1 == len(tx) or x["words"][i + 1] not in ("-", "–"))
                    ):
                        gloss = norm(guarded[3])
                        if ref == "en" and pos == "VERB":
                            gloss = gloss.removeprefix("to ")
                        if (
                            gloss.isalpha()
                            and gloss in (norm(y["words"][j]), norm(ty[j][1]))
                            and not any(
                                norm(c[3]) != norm(guarded[3])
                                and gloss in re.findall(r"[^\W\d_]+", norm(c[3]))
                                for c in choices
                            )
                        ):
                            safe = guarded
                    group = (
                        "content"
                        if content
                        else ("name" if pos == "PROPN" else "grammar")
                    )
                    link = "direct" if single else ("shared" if ids else "none")
                    origin = (
                        "alignment"
                        if full and not tagged
                        else (
                            "POS"
                            if tagged and not ret
                            else "retrieval"
                            if full
                            else "fallback"
                        )
                    )
                    flags = dict(
                        n=1,
                        current=int(base),
                        retrieval=int(bool(ret)),
                        pos=int(bool(post)),
                        lemma=int(bool(tagged)),
                        align=int(bool(full)),
                        strict=int(bool(guarded)),
                        safe=int(bool(safe)),
                        lost=int(bool(ret and not tagged)),
                        direct=int(single),
                    )
                    stat.update(flags)
                    for bucket in (group, link):
                        buckets[bucket].update(flags)

                    def row():
                        return dict(
                            book=book,
                            page=file,
                            index=i,
                            direction=direction,
                            word=w,
                            pos=pos,
                            lemma=lemma,
                            link=link,
                            source=context(x, i),
                            reference=context(y, j) if ids else "",
                            translation=" ".join(y["words"][t] for t in ids),
                            choice=full,
                            options=[c[3] for c in choices[:8]],
                            origin=origin,
                            guard=bool(guarded),
                            retrieve=ret,
                        )

                    keep(audit, origin, row, 120)
                    if safe:
                        keep(audit, "safe", row, 120)
                    if guarded:
                        keep(audit, "strict", row, 120)
                    if ret and not tagged:
                        keep(audit, "lost", row, 60)
                    if ref == "en":
                        keep(audit, "english-" + origin, row, 70)
                    if (
                        lang == "fr"
                        and ref == "en"
                        and w.lower()
                        in (
                            "ai",
                            "suis",
                            "est",
                            "livre",
                            "pièce",
                            "avocat",
                            "conseil",
                            "porte",
                            "je",
                            "maison",
                            "temps",
                            "faire",
                            "n’",
                            "la",
                            "lui",
                            "ses",
                            "ans",
                            "main",
                            "visage",
                            "marché",
                        )
                    ):
                        keep(audit, w.lower(), row, 14)
    assert sum(x["n"] for x in stats.values()) == 2478600
    old = json.load(open("../dictionary-comparison/v3-metrics.json"))["improved"][
        "pairs"
    ]
    assert all(
        s["current"] == old[k]["instant"] and s["n"] == old[k]["n"]
        for k, s in stats.items()
    )
    Path("counts.json").write_text(
        json.dumps(dict(stats=stats, buckets=buckets), indent=2)
    )
    (work / "audit.json").write_text(json.dumps(audit, ensure_ascii=False))
