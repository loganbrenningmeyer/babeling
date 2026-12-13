import collections, csv, json, sqlite3
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
root = out.parents[1]
metrics = json.loads((out / "v3-metrics.json").read_text())
labels = ["Production", "First rebuild", "Improved"]
colors = ["#68778a", "#b95629", "#136b62"]
paths = [
    "storage-rehearsal-2026-12-12/definitions-railway-build",
    "dictionary-20261213T020208Z/definitions",
    "lexicon-v3-final/definitions",
]
dbs = [
    sqlite3.connect((root / "work" / (p + ".sqlite")).as_uri() + "?mode=ro", uri=True)
    for p in paths
]
checks = list(csv.reader((root / "scripts/lexicon/checks.csv").open()))[1:]
rows = [
    sum(map(collections.Counter, m["pairs"].values()), collections.Counter())
    for m in metrics.values()
]
assert len(rows) == 3 and all(r["n"] == 2478600 for r in rows)
with (out / "directions-v3.csv").open("w") as f:
    w = csv.writer(f)
    w.writerow(
        [
            "reading-reference",
            "snapshot",
            "observations",
            "match %",
            "reference %",
            "instant %",
            "any preview %",
            "over 100 %",
            "mean candidate characters",
        ]
    )
    for p in sorted(metrics["prod"]["pairs"]):
        for label, m in zip(labels, metrics.values()):
            r = m["pairs"][p]
            w.writerow(
                [
                    p,
                    label,
                    r["n"],
                    *[
                        round(100 * r[k] / r["n"], 4)
                        for k in ["hit", "ref", "instant", "metadata", "large"]
                    ],
                    round(r["chars"] / r["n"], 1),
                ]
            )
with (out / "checks-v3.csv").open("w") as f:
    w = csv.writer(f)
    w.writerow(["language", "word", "lemma", "expected", *labels])
    for l, t, b, expected in checks:
        w.writerow(
            [
                l,
                t,
                b,
                expected,
                *[
                    int(
                        bool(
                            db.execute(
                                "select 1 from dict_forms where lang=? and form=? and lemma=?",
                                (l, t, b),
                            ).fetchone()
                        )
                    )
                    for db in dbs
                ],
            ]
        )
fig = plt.figure(figsize=(10, 6.2), facecolor="#fafaf8")
ink = "#192f44"


def label(x, y, s, size=11, **kwargs):
    fig.text(x, y, s, fontsize=size, color=kwargs.pop("color", ink), **kwargs)


label(0.04, 0.93, "What the reader can retrieve", 21, weight="bold")
label(
    0.04,
    0.874,
    "2,478,600 token and reference-language pairs   /   500 pages   /   20 reading directions",
)
for x, name, c in zip([0.04, 0.35, 0.66], labels, colors):
    label(x, 0.807, "●  " + name, 12, color=c, weight="bold")
for i, (title, k, scale) in enumerate(
    [
        ("Any entry ↑", "hit", 100),
        ("Requested language ↑", "ref", 100),
        ("Any preview field ↑", "metadata", 100),
        ("Instant gloss ↑", "instant", 1.2),
        ("Over 100 candidates ↓", "large", 3.5),
        ("Mean candidate characters ↓", "chars", 30000),
    ]
):
    x = 0.04 + 0.322 * (i % 3)
    y = 0.545 - 0.33 * (i // 3)
    label(x, y + 0.175, title, 11.5, weight="bold")
    ax = fig.add_axes([x, y, 0.186, 0.15])
    ax.set_axis_off()
    ax.set_xlim(0, scale)
    for j, (c, r) in enumerate(zip(colors, rows)):
        v = r[k] / r["n"] * (1 if k == "chars" else 100)
        ax.barh(2 - j, scale, color="#e7eae9", height=0.52)
        ax.barh(2 - j, v, color=c, height=0.52)
        ax.text(
            scale * 1.045,
            2 - j,
            f"{v:,.0f}"
            if k == "chars"
            else f"{v:.3f}%"
            if i in (3, 4)
            else f"{v:.2f}%",
            va="center",
            color=c,
            fontsize=11,
            weight="bold",
        )
    label(
        x,
        y - 0.032,
        "0 – " + (f"{scale:,} characters" if k == "chars" else f"{scale}%"),
        9,
        color="#54677b",
    )
label(
    0.04,
    0.098,
    "Arrows show the preferred direction. A match does not establish the correct meaning in context.",
    10,
)
label(
    0.04,
    0.054,
    "Preview includes shared lemma or part of speech. Candidate text uses up to ten senses per entry.",
    10,
)
fig.savefig(out / "reader-v3.png", dpi=180)
cases = []
for l, t in [
    x.split()
    for x in [
        "fr ai",
        "fr je",
        "fr n’",
        "fr suis",
        "es casas",
        "de haben",
        "de ich",
        "de computerisierenden",
        "it si",
        "fr ne",
        "es se",
        "en Polish",
        "en lead",
        "fr conseil",
        "fr avocat",
        "fr aux",
        "it donne",
        "it creaturina",
        "it bussa",
        "de größer",
    ]
]:
    variants = []
    for db in dbs:
        links = [
            r[0]
            for r in db.execute(
                "select lemma from dict_forms where lang=? and form=? order by lemma",
                (l, t.lower()),
            )
        ]
        direct = db.execute(
            "select count(*) from dict_entries where lang=? and lemma=?", (l, t.lower())
        ).fetchone()[0]
        variants.append(
            [
                len(links),
                ", ".join(links[:5]) + (" …" if len(links) > 5 else ""),
                direct,
            ]
        )
    cases.append([l, t, variants])
template = (out / "v3-template.html").read_text()
en = sum(
    (
        collections.Counter(v)
        for k, v in metrics["improved"]["pairs"].items()
        if k.endswith("-en")
    ),
    collections.Counter(),
)
table = list(csv.reader((out / "checks-v3.csv").open()))[1:]


def tally(expected, index):
    return sum(row[3] == expected and row[index] == "1" for row in table)


kept = tally("keep", 6)
assert kept == sum(row[3] == "keep" for row in table) and not tally("exclude", 6)
for name, value in dict(
    KEPT=kept,
    BAD=len(table) - kept,
    FIRSTKEEP=tally("keep", 5),
    FIRSTBAD=tally("exclude", 5),
    LOSTREF=f"{rows[-1]['ref_loss']:,}",
    GAINREF=f"{rows[-1]['ref_gain']:,}",
    ENREF=f"{100 * en['ref'] / en['n']:.2f}",
    ENINST=f"{100 * en['instant'] / en['n']:.3f}",
    ENSIM=f"{100 * en['ref_only'] / en['n']:.2f}",
    DBSIZE=f"{metrics['improved']['bytes'] / 1e9:.2f}",
).items():
    template = (
        template.replace(name + " ", str(value) + " ").replace(
            name + "%", str(value) + "%"
        )
        if name != "BAD"
        else template.replace("all BAD ", f"all {value} ")
    )
(out / "comparison.html").write_text(
    template.replace("CASEDATA", json.dumps(cases, ensure_ascii=False))
)

fig = plt.figure(figsize=(10, 3.05), facecolor="#fafaf8")
label(0.04, 0.86, "Targeted mapping checks", 18, weight="bold")
label(
    0.04,
    0.75,
    "Counts on regression fixtures only. These cases were used to develop the rules.",
    10,
)
for i, (title, expected, scale) in enumerate(
    [
        ("Expected links retained ↑", "keep", kept),
        ("Unwanted links still present ↓", "exclude", len(table) - kept),
    ]
):
    x = 0.04 + 0.49 * i
    label(x, 0.61, title, 12, weight="bold")
    ax = fig.add_axes([x + 0.12, 0.14, 0.22, 0.415])
    ax.set_axis_off()
    ax.set_xlim(0, scale)
    for j, (c, name) in enumerate(zip(colors, labels)):
        v = tally(expected, 4 + j)
        ax.barh(2 - j, scale, color="#e7eae9", height=0.48)
        ax.barh(2 - j, v, color=c, height=0.48)
        ax.text(-scale * 0.54, 2 - j, name, va="center", fontsize=10, color=ink)
        ax.text(
            scale * 1.04,
            2 - j,
            f"{v} / {scale}",
            color=c,
            weight="bold",
            va="center",
            fontsize=11,
        )
fig.savefig(out / "mappings-v3.png", dpi=180)
