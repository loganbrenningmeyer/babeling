import csv, json, html
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

p = Path("precision")
s = json.loads((p / "summary.json").read_text())
ink = "#1b3246"
muted = "#506475"
green = "#087468"
rust = "#b34e2b"
grey = "#aab9c5"
fig = plt.figure(figsize=(10.4, 5.75), facecolor="#f9faf8")


def label(x, y, a, sz=11, c=ink, b=False):
    fig.text(x, y, a, fontsize=sz, color=c, weight="bold" if b else "normal")


names = ["Two-way lookup", "Noun phrases", "Concrete list"]
label(0.036, 0.922, "Would the instant definition be safe to show?", 20, b=True)
label(
    0.036,
    0.856,
    "Separate page samples from 50 books   /   600 reviewed cases per rule   /   99.5% working target",
    11,
)
label(0.036, 0.76, "Rule", 12, b=True)
label(0.235, 0.76, "Eligible clicks", 12, b=True)
label(0.575, 0.76, "Passed context review", 12, b=True)
label(0.872, 0.76, "Defer", 12, b=True)
ax = fig.add_axes([0.235, 0.27, 0.222, 0.406])
bx = fig.add_axes([0.575, 0.27, 0.202, 0.406])
for a in (ax, bx):
    a.set_ylim(-0.5, 2.5)
    a.set_yticks([])
    a.spines[:].set_visible(False)
    a.set_facecolor("#f9faf8")
    a.tick_params(length=0, labelcolor=muted, pad=4)
ax.set_xlim(0, 7)
ax.set_xticks([0, 3.5, 7], ["0", "3.5%", "7%"])
bx.set_xlim(95, 100)
bx.set_xticks([95, 97.5, 100], ["95%", "97.5%", "100%"])
bx.axvline(99.5, color=rust, linestyle="--", lw=1.5)
for i, r in enumerate(s):
    y = 2 - i
    fy = 0.594 - 0.13533 * i
    label(0.036, fy + 0.01, names[i], 11.5, b=True)
    label(0.036, fy - 0.031, f"{r['pages']} pages", 10, muted)
    ax.barh(y + 0.14, r["before"], height=0.2, color=grey)
    ax.barh(y - 0.14, r["coverage"], height=0.2, color=green)
    ax.text(
        7.18, y + 0.14, f"{r['before']:.2f}%", va="center", fontsize=10, color=muted
    )
    ax.text(
        7.18,
        y - 0.14,
        f"{r['coverage']:.3f}%",
        va="center",
        fontsize=10,
        color=green,
        weight="bold",
    )
    bx.hlines(y, 95, 100, lw=1, color="#dae1e2")
    bx.plot([r["bound"], r["pct"]], [y, y], color=green, lw=2, marker="|", ms=11)
    bx.plot(r["pct"], y, "o", ms=9, color=green)
    bx.text(
        100.16,
        y,
        f"{r['pct']:.2f}%",
        va="center",
        fontsize=10.5,
        color=ink,
        weight="bold",
    )
    label(0.873, fy, f"{600 - r['accepted']} / 600", 11, rust, True)
label(0.036, 0.151, "■  Previous narrow rule", 10, muted, True)
label(0.31, 0.151, "■  Tested rule", 10, green, True)
label(0.575, 0.151, "●  Observed      ├──  95% lower bound", 10, green, True)
label(
    0.036,
    0.085,
    "Coverage counts letter-containing tokens per reference language. Uncertainty and partial meanings count as deferrals.",
    9.3,
    muted,
)
label(
    0.036,
    0.045,
    "Assistant review. Last two trials count reverse links once. Bounds assume independence and are only illustrative.",
    9.3,
    muted,
)
fig.savefig(p / "precision.png", dpi=175)
records = []
for name, path in zip(names, [p, p / "confirmation", p / "concrete"]):
    for row in csv.DictReader((path / "review.csv").open()):
        g = row.get("group", "random")
        if g != "random":
            name2 = "Novel lemmas" if g == "breadth" else "Previous rule"
        else:
            name2 = name
        records.append(
            [
                name2,
                row["decision"],
                row["pair"],
                row["book"],
                row["page"].split(".")[0],
                row["source"],
                row["gloss"],
                row["translated"],
                row["reason"],
                row.get("cluster", row["id"]),
            ]
        )
doc = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Can we skip the model? · Babeling</title>
<style>body{max-width:1180px;margin:32px auto;padding:0 4%;color:#1b3246;background:#f9faf8;font:16px/1.55 system-ui}h1,h2{font:normal 43px Georgia;margin:20px 0 10px}h2{font-size:29px}a{color:#08695e}img{max-width:100%}p{max-width:88ch}select,input{font:inherit;padding:8px;border:1px solid #9aaab3;border-radius:5px;background:white;max-width:100%}div{overflow:auto;max-height:680px}table{border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:10px;vertical-align:top;border-bottom:1px solid #d7dede}th{position:sticky;top:0;background:#e1edeb}td:nth-child(2),td:nth-child(4){min-width:210px}nav{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin:15px 0}b{color:#9d431f}</style>
<small>BABELING / READER EXPERIMENTS</small><h1>When should the reader wait?</h1>
<p><strong>Keep the fallback for unseen contexts.</strong> All three rules accepted some definitions that needed more context. Two-way lookup can repeat an idiom in two languages. Even a fixed list of concrete meanings can match a metaphor or one piece of a phrase.</p>
<nav><a href="../index.html">Earlier results</a><a href="coverage.csv">Coverage by direction</a><a href="README.md">Method and limitations</a><a href="concepts.txt">Concrete vocabulary</a></nav>
<a href="precision.png"><img src="precision.png" alt="All three instant definition rules miss the near-certainty target"></a>
<p>Each trial used a fresh set of pages. Two-way lookup required the dictionary and alignment to support the same noun or adjective in both languages. The second trial restricted nouns to simple phrases with one gloss in each direction. The last trial tested a separate list of concrete translations and required a determiner on both sides.</p>
<h2>Inspect the judgments</h2><p>Search the words in brackets, the translation, a book or a pair such as fr-en. The last two trials show both directions of each reviewed pair with the same case ID. Defer includes partial readings and cases where I could not verify the contextual sense.</p>
<nav><select aria-label="Rule" id="rule"><option>All rules</option><option>Two-way lookup</option><option>Noun phrases</option><option>Concrete list</option><option>Novel lemmas</option><option>Previous rule</option></select><select aria-label="Decision" id="status"><option>defer</option><option>accept</option><option>both</option></select><input type=search placeholder="Search examples" aria-label="Search examples"><span id="count"></span></nav>
<div><table><thead><tr><th>Rule / book / page file<th>Reading context<th>Proposed gloss<th>Translation<th>Review</tr></thead><tbody></tbody></table></div>
<nav>Reviewed CSV files <a href="review.csv">First trial and checks</a><a href="confirmation/review.csv">Noun phrases</a><a href="concrete/review.csv">Concrete list</a></nav>
<script>const rows=DATA;const [rule,decision,q]=document.querySelectorAll('select,input');function show(){
const found=rows.filter(r=>(!rule.selectedIndex||r[0]===rule.value)&&(decision.value==='both'||r[1]===decision.value)&&r.join(' ').toLowerCase().includes(q.value.toLowerCase()));
document.querySelector('#count').textContent=found.length+' directional rows';const body=document.querySelector('tbody');body.replaceChildren();
for(const r of found){const tr=body.insertRow();for(const text of [r[0]+' #'+r[9]+' · '+r[2]+' · '+r[3]+' / '+r[4],r[5],r[6],r[7],r[8]||r[1]])tr.insertCell().textContent=text;}}
for(const x of [rule,decision,q])x.oninput=show;show()</script></html>"""
(p / "index.html").write_text(
    doc.replace("DATA", json.dumps(records, ensure_ascii=False).replace("<", "\\u003c"))
)
