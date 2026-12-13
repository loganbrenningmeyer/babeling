import pickle, random, collections, csv, sys, re
from corpus import tmp, out


def draw():
    rows = pickle.loads((tmp / "rows.pkl").read_bytes())
    rng = random.Random(61213)
    final = [r for r in rows if r[7] == 4]
    sample = rng.sample(final, 600)
    seen = {(r[0][:2], r[5]) for r in sample}
    extra = []
    rng.shuffle(final)
    for d in sorted({r[0] for r in rows}):
        n = 0
        for r in final:
            k = (r[0][:2], r[5])
            if r[0] == d and k not in seen:
                seen.add(k)
                extra.append(r)
                n += 1
                if n == 10:
                    break
        assert n == 10, (d, n)
    baseline = rng.sample(rows, 100)
    with (out / "draw.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(
            "id group pair book page token pos lemma gloss stage source translated".split()
        )
        for i, r in enumerate(sample + extra + baseline):
            w.writerow(
                [i, "random" if i < 600 else "breadth" if i < 800 else "baseline", *r]
            )
    print("distinct words", len(seen))


def view(start, end):
    rows = list(csv.DictReader((out / "draw.csv").open()))
    for r in rows[start:end]:
        s = r["source"].split()
        idx = next(i for i, v in enumerate(s) if v.startswith("[") and v.endswith("]"))
        print(
            r["id"], r["pair"], " ".join(s[max(0, idx - 4) : idx + 5]), ">", r["gloss"]
        )


if __name__ == "__main__":
    if len(sys.argv) == 1:
        draw()
    else:
        view(*map(int, sys.argv[1:]))
