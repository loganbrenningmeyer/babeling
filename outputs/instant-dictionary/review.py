from sample import work
import csv, json, collections

a = json.loads((work / "audit.json").read_text())
old = (
    json.loads((work / "audit-first.json").read_text())
    if (work / "audit-first.json").exists()
    else None
)
# Human-readable assessment by the assistant. Partial includes a plausible translation
# with competing meanings, misleading inflection or an incomplete construction.
labels = {
    "retrieval": (40, [3, 8, 11, 25, 31, 36], [9]),
    "POS": (
        40,
        [0, 4, 5, 6, 12, 14, 15, 18, 19, 20, 21, 25, 29, 30, 33, 37],
        [9, 13, 24, 32, 36, 38],
    ),
    "alignment": (40, [0, 2, 26, 34, 36, 37], [32]),
    "strict": (40, [11, 36], [22, 23]),
    "safe": (60, [0, 2, 12, 16, 17, 23, 38], []),
}
notes = {
    ("retrieval", 9): "Of course is a unit. Literal di misses the expression.",
    ("POS", 13): "Nominative note conflicts with accusative den.",
    ("POS", 24): "The separated prefix ein changes halten to einhalten.",
    ("POS", 36): "Verb meaning I despise, tagged as a noun.",
    (
        "alignment",
        32,
    ): "The gloss for mon contains a restriction that does not describe plural mes.",
    ("strict", 22): "Documents in a case, not the material.",
    ("strict", 23): "Part of the compound tambour-major.",
}
review = []
for k, (n, partial, bad) in labels.items():
    if old and k != "safe":
        assert a[k][:n] == old[k][:n]
    for i, r in enumerate(a[k][:n]):
        review.append(
            dict(
                batch=k,
                id=i,
                judgment="wrong"
                if i in bad
                else "partial"
                if i in partial
                else "usable",
                note=notes.get((k, i), ""),
                **r,
            )
        )
    print(k, collections.Counter(r["judgment"] for r in review if r["batch"] == k))
with open("review.csv", "w") as f:
    w = csv.DictWriter(f, fieldnames=list(review[0]))
    w.writeheader()
    w.writerows(review)
