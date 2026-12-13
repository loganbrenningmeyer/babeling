import gzip, json, random
from pathlib import Path

work = Path("../../work/instant-dictionary")
root = Path(
    Path("~/.config/babeling/catalog-mirror").expanduser().read_text().strip()
).parent


def pages():
    rng = random.Random(20261212)
    for book in sorted(json.loads((root / "releases.json").read_text())):
        files = sorted((root / book / "pages").glob("*.json.gz"))
        for file in rng.sample(files, min(10, len(files))):
            with gzip.open(file) as f:
                yield book, file.name, json.load(f)["alignments"]


def key(x):
    return tuple(x["words"]), tuple(map(bool, x["spaces"]))


if __name__ == "__main__":
    import spacy, pickle
    from spacy.tokens import Doc

    docs = {l: {} for l in "en fr de es it".split()}
    for b, f, a in pages():
        for pair, v in a.items():
            if v:
                for lang, side in zip(pair.split("-"), ["src", "tgt"]):
                    docs[lang][key(v[side])] = None
    for l, d in docs.items():
        nlp = spacy.load(
            l + "_core_" + ("web" if l == "en" else "news") + "_sm", exclude=["ner"]
        )
        print(l, len(d), nlp.pipe_names, flush=True)
        for k, doc in zip(
            d,
            nlp.pipe((Doc(nlp.vocab, words=w, spaces=s) for w, s in d), batch_size=16),
            strict=True,
        ):
            assert len(doc) == len(k[0])
            d[k] = [(t.pos_, t.lemma_.lower()) for t in doc]
        (work / (l + ".pickle")).write_bytes(pickle.dumps(d))
