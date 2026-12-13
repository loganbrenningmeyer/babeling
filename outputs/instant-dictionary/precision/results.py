from pathlib import Path
import collections, csv, json, math, html

p = Path("precision")


def low(n, k):
    # Invert the binomial tail with no asymptotic approximation
    lo = 0.0
    hi = 1.0
    for _ in range(65):
        mid = (lo + hi) / 2
        if (
            sum(
                math.comb(n, i) * (1 - mid) ** i * mid ** (n - i)
                for i in range(n - k + 1)
            )
            < 0.05
        ):
            lo = mid
        else:
            hi = mid
    return 100 * lo


tests = []
pages = set()
with (p / "coverage.csv").open("w") as file:
    writer = csv.writer(file)
    writer.writerow(
        [
            "sample",
            "reading-reference",
            "tokens",
            "prior narrow",
            "syntax",
            "forward",
            "reverse",
            "final",
            "prior %",
            "final %",
        ]
    )
    for name, path in [
        ("Reciprocal", p),
        ("Noun", p / "confirmation"),
        ("Concrete", p / "concrete"),
    ]:
        data = json.loads((path / "counts.json").read_text())
        files = set(map(tuple, json.loads((path / "pages.json").read_text())))
        assert not pages.intersection(files)
        pages.update(files)
        total = sum(map(collections.Counter, data.values()), collections.Counter())
        for direction, v in [("ALL", total), *sorted(data.items())]:
            last = "4" if path == p else "5"
            writer.writerow(
                [
                    name,
                    direction,
                    v["tokens"],
                    *[v.get(i, 0) for i in ["1", "2", "3", "4", last]],
                    100 * v["1"] / v["tokens"],
                    100 * v.get(last, 0) / v["tokens"],
                ]
            )
        records = list(csv.DictReader((path / "review.csv").open()))
        if path == p:
            records = [r for r in records if r["group"] == "random"]
        sample = {r.get("cluster", r["id"]): r["decision"] == "accept" for r in records}
        n = len(sample)
        k = sum(sample.values())
        summary = dict(
            name=name,
            pages=len(files),
            tokens=total["tokens"],
            eligible=total[last],
            before=100 * total["1"] / total["tokens"],
            coverage=100 * total[last] / total["tokens"],
            accepted=k,
            reviewed=n,
            pct=100 * k / n,
            bound=low(n, k),
            books=len(set(r["book"] for r in records)),
            lemmas=len(set((r["pair"][:2], r["lemma"]) for r in records)),
            dirs=len(set(r["pair"] for r in records)),
        )
        print(summary)
        tests.append(summary)
(p / "summary.json").write_text(json.dumps(tests, indent=2))
