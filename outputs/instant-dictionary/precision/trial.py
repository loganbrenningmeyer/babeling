from corpus import third, second, pages, key, tmp, out
from run import candidates, match, norm, fetch, db, POS
import collections, csv, functools, json, pickle, random, re

# Use only dictionary glosses explicitly supported by morphological analysis.
risk = {
    "archaic",
    "obsolete",
    "rare",
    "abbreviation",
    "alt-of",
    "initialism",
    "dialectal",
    "dated",
    "historical",
    "figurative",
    "pejorative",
    "slang",
    "nonstandard",
    "form-of",
    "misspelling",
    "error-unrecognized-form",
}


@functools.lru_cache(120000)
def evidence(l, r, w, lemma, p, other):
    pos = POS[p][0]
    records = [x for x in fetch(l, w)[1].get(r, ()) if x[2] == pos]
    if not records or {x[0] for x in records} != {lemma}:
        return False
    hits = []
    for sp, raw in db.execute(
        "SELECT spelling,senses_json FROM dict_entries WHERE lang=? and lemma=? and pos=? and gloss_lang=?",
        (l, lemma, pos, r),
    ):
        for sense in json.loads(raw):
            g = norm(sense["gloss"])
            if other in re.findall(r"[^\W\d_]+", g):
                if g != other or risk.intersection(sense["tags"]):
                    return False
                hits.append(sp)
    return len(hits) == 1


def local(x, t, i, l):
    token = x["words"][i]
    p, lemma, dep, num = t[i]
    if not token.isalpha() or len(token) < 3 or len(lemma) < 3 or not lemma.isalpha():
        return False
    if dep.lower().split(":")[0] in (
        "flat",
        "fixed",
        "compound",
        "goeswith",
        "mwe",
        "name",
        "appos",
        "vocative",
        "prt",
        "svp",
    ):
        return False
    if (
        l != "de"
        and token != token.lower()
        and i
        and x["sentIds"][i] == x["sentIds"][i - 1]
    ):
        return False
    if token.isupper():
        return False
    for j in (i - 1, i + 1):
        if 0 <= j < len(t) and x["sentIds"][i] == x["sentIds"][j]:
            if x["words"][j] in ("-", "–", "—", "/", "’", "'") or t[j][0] in (
                "PROPN",
                "PART",
            ):
                return False
            if p == "NOUN" and t[j][0] == "NOUN":
                return False
    return True


def window(x, i):
    return " ".join(
        ("[" + x["words"][a] + "]" if a == i else x["words"][a])
        for a in range(max(0, i - 11), min(len(x["words"]), i + 12))
        if x["sentIds"][a] == x["sentIds"][i]
    )


def decide(l, r, x, y, tx, ty, i, j):
    w = x["words"][i]
    pos, lemma = tx[i][:2]
    if pos not in ("NOUN", "ADJ", "ADV", "VERB") or pos != ty[j][0] or len(w) <= 1:
        return
    if (i and x["words"][i - 1] in ("-", "–")) or (
        i + 1 < len(tx) and x["words"][i + 1] in ("-", "–")
    ):
        return
    target = y["words"][j]
    root = ty[j][1]
    choice = match(l, r, w, pos, lemma, norm(target), norm(root))
    if not choice:
        return
    gloss = norm(choice[3])
    if r == "en" and pos == "VERB":
        gloss = gloss.removeprefix("to ")
    if not gloss.isalpha() or gloss not in (norm(target), norm(root)):
        return
    if any(
        norm(c[3]) != norm(choice[3]) and gloss in re.findall(r"[^\W\d_]+", norm(c[3]))
        for c in candidates(l, r, w, pos, lemma)[4]
    ):
        return
    stage = 1
    if (
        pos in ("NOUN", "ADJ")
        and choice[0] == lemma
        and gloss == root
        and local(x, tx, i, l)
        and local(y, ty, j, r)
        and (pos != "NOUN" or tx[i][3] == ty[j][3] or "[]" in (tx[i][3], ty[j][3]))
    ):
        stage = 2
        if evidence(l, r, w.lower(), lemma, pos, root):
            stage = 3
            if evidence(r, l, target.lower(), root, pos, lemma):
                stage = 4
    return stage, choice


def anchor(l, r, x, t, i, gloss):
    # Plain noun phrases anchored by a determiner on both sides. Avoid
    # possessive/body idioms, complex morphology and dictionary polysemy.
    word = x["words"][i].lower()
    lemma = t[i][1]
    if t[i][0] != "NOUN" or len(lemma) < 4 or not lemma.isalpha():
        return False
    start = i - 1
    if start >= 0 and t[start][0] == "ADJ":
        start -= 1
    if start < 0 or t[start][0] != "DET" or x["sentIds"][start] != x["sentIds"][i]:
        return False
    if t[i][2].lower().split(":")[0] in {"obl", "pobj", "nmod"}:
        return False
    if start > 0 and t[start - 1][0] == "ADP":
        return False
    hits = [norm(v[3]) for v in fetch(l, word)[1].get(r, ()) if v[2] == "noun"]
    return hits == [gloss]


def approved_pairs():
    lines = (out.parent / "concepts.txt").read_text().splitlines()
    labels = lines[0].split()
    allowed = set()
    for line in lines[1:]:
        row = dict(zip(labels, line.split(), strict=True))
        for l, s in row.items():
            for r, t in row.items():
                if l != r:
                    allowed.add((l, s, r, t))
    return allowed


def trial():
    allowed = approved_pairs() if third else set()
    tags = {
        l: pickle.loads((tmp / (l + ".pickle")).read_bytes())
        for l in ("fr", "it", "es", "de", "en")
    }
    counts = collections.defaultdict(collections.Counter)
    records = []
    pageids = []
    for n, (book, file, a) in enumerate(pages()):
        if n % 100 == 0:
            print(n, flush=True)
        pageids.append((book, file))
        for pair, v in a.items():
            if not v:
                continue
            for reverse in (False, True):
                l, r = pair.split("-")[:: -1 if reverse else 1]
                x, y = (v["tgt"], v["src"]) if reverse else (v["src"], v["tgt"])
                xy, yx = (
                    v["align"][k]
                    for k in (
                        ["tgtToSrc", "srcToTgt"]
                        if reverse
                        else ["srcToTgt", "tgtToSrc"]
                    )
                )
                tx, ty = tags[l][key(x)], tags[r][key(y)]
                c = counts[l + "-" + r]
                for i, w in enumerate(x["words"]):
                    if not any(z.isalpha() for z in w):
                        continue
                    c["tokens"] += 1
                    ids = xy.get(str(i), [])
                    if len(ids) != 1 or yx.get(str(ids[0])) != [i]:
                        continue
                    j = ids[0]
                    result = decide(l, r, x, y, tx, ty, i, j)
                    if not result:
                        continue
                    stage, choice = result
                    if (
                        third
                        and stage == 4
                        and tx[i][0] == "NOUN"
                        and (l, tx[i][1], r, ty[j][1]) in allowed
                    ):

                        def determined(x, tx, i):
                            start = i - 2 if i and tx[i - 1][0] == "ADJ" else i - 1
                            return (
                                start >= 0
                                and tx[start][0] == "DET"
                                and x["sentIds"][start] == x["sentIds"][i]
                                and len(x["sentToWordIds"][str(x["sentIds"][i])]) >= 5
                            )

                        if determined(x, tx, i) and determined(y, ty, j):
                            stage = 5
                    if (
                        not third
                        and second
                        and stage == 4
                        and tx[i][1] != ty[j][1]
                        and anchor(l, r, x, tx, i, ty[j][1])
                        and anchor(r, l, y, ty, j, tx[i][1])
                    ):
                        stage = 5
                    for k in range(1, stage + 1):
                        c[str(k)] += 1
                    records.append(
                        (
                            l + "-" + r,
                            book,
                            file,
                            i,
                            tx[i][0],
                            choice[0],
                            choice[3],
                            stage,
                            window(x, i),
                            window(y, j),
                        )
                    )
    print(len(records), sum(counts.values(), collections.Counter()), flush=True)
    (tmp / "rows.pkl").write_bytes(pickle.dumps(records))
    (out / "counts.json").write_text(json.dumps(counts, indent=2))
    (out / "pages.json").write_text(json.dumps(pageids))


if __name__ == "__main__":
    trial()
