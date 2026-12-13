import os, sys, gzip, json, pickle, random
from pathlib import Path
from sample import root, work, key

out = Path("precision")
third = os.getenv("THIRD") == "1"
second = third or os.getenv("SECOND") == "1"
tmp = work / ("concrete" if third else "confirmation" if second else "precision")
tmp.mkdir(exist_ok=True, parents=True)
if second:
    out = out / ("concrete" if third else "confirmation")
    out.mkdir(exist_ok=True)


def files():
    last = random.Random(15027)
    fresh = random.Random(428741)
    prev = random.Random(20261212)
    draw = random.Random(20261213)
    for b in sorted(json.loads((root / "releases.json").read_text())):
        paths = sorted((root / b / "pages").glob("*.json.gz"))
        old = set(prev.sample(paths, 10))
        first = draw.sample([x for x in paths if x not in old], 12)
        hold = fresh.sample([x for x in paths if x not in old and x not in first], 8)
        remain = [x for x in paths if x not in old and x not in first and x not in hold]
        for file in (
            last.sample(remain, min(len(remain), 20))
            if third
            else hold
            if second
            else first
        ):
            yield b, file


def pages():
    for b, f in files():
        with gzip.open(f) as g:
            yield b, f.name, json.load(g)["alignments"]


if __name__ == "__main__":
    import spacy
    from spacy.tokens import Doc

    l = sys.argv[1]
    docs = {}
    for b, f, a in pages():
        for pair, v in a.items():
            if v and l in pair.split("-"):
                block = v["src" if pair.startswith(l) else "tgt"]
                docs[key(block)] = None
    nlp = spacy.load(
        l + "_core_" + ("web" if l == "en" else "news") + "_sm", exclude=["ner"]
    )
    print(l, len(docs), flush=True)
    for k, doc in zip(
        docs,
        nlp.pipe((Doc(nlp.vocab, words=w, spaces=s) for w, s in docs), batch_size=16),
        strict=True,
    ):
        assert len(doc) == len(k[0])
        docs[k] = [
            (t.pos_, t.lemma_.lower(), t.dep_, str(t.morph.get("Number")[:1]))
            for t in doc
        ]
    (tmp / (l + ".pickle")).write_bytes(pickle.dumps(docs))
