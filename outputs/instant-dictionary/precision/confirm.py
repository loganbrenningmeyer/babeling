from corpus import tmp, out, second
import random, pickle, csv, collections, sys

assert second
rows = [r for r in pickle.loads((tmp / "rows.pkl").read_bytes()) if r[7] == 5]
random.Random(81888).shuffle(rows)
if len(sys.argv) == 1:
    print(
        len(rows),
        len({(r[0][:2], r[5]) for r in rows}),
        len(set((r[1], r[2], min(r[8], r[9]), max(r[8], r[9])) for r in rows)),
    )
    print(collections.Counter(r[0] for r in rows))
    with (out / "draw.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(
            "id pair book page token pos lemma gloss stage source translated".split()
        )
        for i, r in enumerate(rows):
            w.writerow([i, *r])
else:
    seen = {}
    for i, r in enumerate(rows[: int(sys.argv[2])]):
        a = (r[0], r[8])
        b = (r[0][3:] + "-" + r[0][:2], r[9])
        if i >= int(sys.argv[1]):
            if b in seen and rows[seen[b]][8] == r[9] and rows[seen[b]][9] == r[8]:
                print(i, "reverse", seen[b], r[5], r[6])
            else:
                words = r[8].split()
                j = next(
                    j
                    for j, z in enumerate(words)
                    if z.startswith("[") and z.endswith("]")
                )
                print(i, r[0], *words[max(0, j - 3) : j + 4], ">", r[6])
        seen[a] = i
