from pairs import pairs
import sys

if len(sys.argv) == 3:
    for i in range(int(sys.argv[1]), min(len(pairs), int(sys.argv[2]))):
        a, b = pairs[i]
        s = a["source"].split()
        j = next(j for j, z in enumerate(s) if z.startswith("[") and z.endswith("]"))
        print(i, a["pair"], *s[max(0, j - 2) : j + 3], a["gloss"])
else:
    for i in sys.argv[1:]:
        a, b = pairs[int(i)]
        print(i, a["book"], a["source"], "|", b["source"])
