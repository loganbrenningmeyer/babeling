import csv, sys

a = list(csv.DictReader(open("precision/draw.csv")))
for i in sys.argv[1:]:
    r = a[int(i)]
    print(i, r["book"], r["lemma"], r["pos"], r["source"], "|", r["translated"])
