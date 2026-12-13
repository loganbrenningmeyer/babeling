from stats import data, t, en, work
import csv, json, collections, html
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

d = data["stats"]


def rate(r, k):
    return r[k] * 100 / r["n"]


with open("coverage.csv", "w") as f:
    w = csv.writer(f)
    w.writerow(["direction_or_group", *t.keys(), *[k + "_%" for k in t if k != "n"]])
    for name, r in {
        "all": t,
        "English definitions": en,
        **dict(sorted(d.items())),
        **data["buckets"],
    }.items():
        w.writerow(
            [name, *[r[k] for k in t], *[round(rate(r, k), 4) for k in t if k != "n"]]
        )
cases = list(csv.DictReader(open("review.csv")))
fig = plt.figure(figsize=(10, 8.4), facecolor="#fafaf8")
ink = "#172d42"
teal = "#07766b"
blue = "#45629b"
grey = "#586b7e"
gold = "#e9ae53"
rust = "#ae422d"


def label(x, y, s, size=11, c=ink, b=False):
    fig.text(x, y, s, fontsize=size, color=c, weight="bold" if b else "normal")


label(0.035, 0.948, "Instant dictionary answers in the catalog", 20, b=True)
label(
    0.035,
    0.909,
    "Share of potential clicks with a proposed gloss  ·  Higher coverage does not establish accuracy.",
    11,
)
label(0.035, 0.863, "●  All directions  (2,478,600 token pairs)", 11, teal, True)
label(0.525, 0.863, "●  English definitions  (494,142 pairs)", 11, blue, True)
ax = fig.add_axes([0.279, 0.494, 0.64, 0.35])
ax.set_xlim(0, 51)
ax.set_ylim(-0.6, 5.65)
ax.axis("off")
for i, (k, name) in enumerate(
    zip(
        ["current", "retrieval", "pos", "lemma", "align", "safe"],
        [
            "Current reader rule",
            "Improved retrieval",
            "+ POS filtering",
            "+ Lemma preference",
            "+ Alignment matching",
            "Narrow rule instead",
        ],
    )
):
    y = 5 - i
    ax.text(
        -1,
        y,
        name,
        ha="right",
        va="center",
        size=11,
        color=ink,
        weight="bold" if i in (4, 5) else "normal",
    )
    for a, c, offset in [(t, teal, 0.165), (en, blue, -0.165)]:
        v = rate(a, k)
        ax.barh(y + offset, v, height=0.26, color=c)
        ax.text(
            v + 0.5,
            y + offset,
            (f"{v:.3f}%" if i == 0 else f"{v:.2f}%"),
            va="center",
            color=c,
            fontsize=10,
            weight="bold",
        )
ax.axhline(0.50, color="#c7ced1", lw=1)
label(0.035, 0.453, "How useful were the selected meanings?", 16, b=True)
label(
    0.035,
    0.414,
    "Assistant review of sampled occurrences  ·  Counts are usable / partial / wrong, in that order.",
    10.8,
)
for x, s, c in [
    (0.035, "Usable", teal),
    (0.21, "Partial", "#9c6206"),
    (0.38, "Wrong", rust),
]:
    label(x, 0.376, "●  " + s, 11, c, True)
ax = fig.add_axes([0.279, 0.122, 0.555, 0.242])
ax.set_xlim(0, 1)
ax.set_ylim(-0.55, 4.6)
ax.axis("off")
for i, (k, n) in enumerate(
    zip(
        ["retrieval", "POS", "alignment", "strict", "safe"],
        [
            "Retrieval retained",
            "Added by POS / lemma",
            "Added by alignment",
            "Content + alignment",
            "Narrow rule",
        ],
    )
):
    cc = collections.Counter(r["judgment"] for r in cases if r["batch"] == k)
    v = [cc[m] for m in ["usable", "partial", "wrong"]]
    ax.text(-0.022, 4 - i, n, ha="right", va="center", fontsize=10.8, color=ink)
    start = 0
    for num, c in zip(v, [teal, gold, rust]):
        ax.barh(4 - i, num / sum(v), left=start, height=0.58, color=c)
        start += num / sum(v)
    ax.text(
        1.02,
        4 - i,
        " / ".join(map(str, v)),
        va="center",
        fontsize=11,
        weight="bold",
        color=ink,
    )
ax.axhline(1.5, color="#c7ced1", lw=1)
label(
    0.035,
    0.075,
    "The last two review rows test alternative rules. The narrow rule requires matching content POS and",
    10,
    grey,
)
label(
    0.035,
    0.045,
    "an unqualified single-word gloss. Small samples, no independent gold labels. No LLM calls.",
    10,
    grey,
)
fig.savefig("instant.png", dpi=180)
a = json.loads((work / "audit.json").read_text())
examples = [
    ("maison", 2, "House is the right noun here."),
    ("maison", 4, "Wrong. The business is a firm."),
    ("suis", 2, "Am supports the verb être."),
    ("livre", 0, "Book wins over units of weight or currency."),
    ("pièce", 3, "Play is explicitly present."),
    ("pièce", 0, "Room occurs inside a longer gloss."),
    ("pièce", 4, "Coin occurs inside an explanation."),
    ("ai", 1, "Did does not specify the function of avoir."),
    ("porte", 1, "Door occurs in two senses."),
    ("strict", 22, "Paper as material is wrong for these documents."),
]


def row(cells):
    return (
        "<tr>"
        + "".join("<td>" + html.escape(str(c)) + "</td>" for c in cells)
        + "</tr>"
    )


out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Instant definitions · Babeling</title>
<style>body{max-width:1060px;margin:2rem auto;padding:0 4%;background:#fafaf8;color:#172d42;font:16px/1.5 system-ui}h1,h2{font-family:Georgia;font-weight:400;font-size:2.1rem}h1{font-size:3rem;margin:1rem 0}a{color:#12695f}img{max-width:100%}table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:8px;vertical-align:top;text-align:left;border-bottom:1px solid #ccd4dd}th{background:#e4eeeb;position:sticky;top:0}div{overflow:auto;max-height:680px}input{padding:12px;width:100%;font:inherit;margin-bottom:12px}p{max-width:86ch}</style>
<small>BABELING  /  OFFLINE READER TEST</small><h1>Instant definitions</h1>
<a href="precision/index.html">Near-certainty trials</a> · <a href="../dictionary-comparison/comparison.html">Dictionary comparison</a> · <a href="coverage.csv">Coverage CSV</a> · <a href="review.csv">Reviewed examples CSV</a> · <a href="README.md">Method</a>
<p>Same improved SQLite dictionary throughout. Ten seeded pages per book across 50 books and 20 reading directions. Each letter-containing word counts once per reference language, including repetitions and front matter. No reader or model calls were changed.</p>
<a href="instant.png"><img src="instant.png" alt="Instant answer coverage and sample review"></a>
<h2>Where the rules succeed and fail</h2><div><table><tr><th>Book / page file<th>Clicked word<th>Aligned text<th>Broad answer<th>Review</tr>"""
for k, i, note in examples:
    r = a[k][i]
    out += row(
        [
            r["book"] + " / " + r["page"].split(".")[0],
            r["source"],
            r["translation"],
            (r["choice"] or ["Defer"])[-1],
            note,
        ]
    )
out += "</table></div><h2>Reading language → definition language</h2><p>All values after the sample size are percentages. POS filtering can remove a previously available answer. Alignment only adds answers for unresolved cases. The narrow rule is independent.</p><div><table><tr><th>Pair<th>Sample<th>Current<th>Retrieval<th>+ POS<th>+ Lemma<th>+ Alignment<th>Narrow</tr>"
for pair, r in sorted(d.items()):
    out += row(
        [
            pair.replace("-", " → "),
            f"{r['n']:,}",
            *[
                f"{rate(r, k):.3f}"
                for k in ["current", "retrieval", "pos", "lemma", "align", "safe"]
            ],
        ]
    )
out += """</table></div><h2>Review the examples</h2><p>Search by word, language pair, book, rule or judgment. “Strict” requires corroborating one-to-one alignment on content words. “Safe” is the narrower experimental rule. Neither is validated for production.</p><input type=search placeholder="Try wrong, partial, de-en, Sherlock…" aria-label="Filter examples"><div><table><thead><tr><th>Rule / pair<th>Book / page file<th>Reading context<th>Translation<th>Gloss<th>Assessment</tr></thead><tbody>"""
import ast

for r in cases:
    out += row(
        [
            r["batch"] + " · " + r["direction"],
            r["book"] + " / " + r["page"].split(".")[0],
            r["source"],
            r["reference"],
            ast.literal_eval(r["choice"])[-1],
            r["judgment"] + " " + r["note"],
        ]
    )
Path("index.html").write_text(
    out
    + """</tbody></table></div><script>document.querySelector('input').oninput=e=>document.querySelectorAll('table:last-child tbody tr').forEach(r=>{if(r.closest('table').querySelector('thead'))r.hidden=!r.textContent.toLowerCase().includes(e.target.value.toLowerCase())})</script></html>"""
)
