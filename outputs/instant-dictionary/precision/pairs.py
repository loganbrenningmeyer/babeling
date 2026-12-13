from corpus import out, second
import csv, sys, collections

assert second
groups = collections.defaultdict(list)
for r in csv.DictReader((out / "draw.csv").open()):
    k = (
        r["book"],
        r["page"],
        tuple(sorted((r["source"], r["translated"]))),
        tuple(sorted(r["pair"].split("-"))),
    )
    groups[k].append(r)
assert all(len(x) == 2 for x in groups.values())
pairs = list(groups.values())


def small(s):
    words = s.split()
    j = next(j for j, z in enumerate(words) if z.startswith("[") and z.endswith("]"))
    return " ".join(words[max(0, j - 3) : j + 4])


if __name__ == "__main__":
    for i in range(int(sys.argv[1]), min(len(pairs), int(sys.argv[2]))):
        a, b = pairs[i]
        assert a["source"] == b["translated"]
        print(i, a["pair"], small(a["source"]), "/", a["gloss"])
