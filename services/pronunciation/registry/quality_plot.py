"""Render a saved quality snapshot, separating automated checks from ASR agreement."""

import json
from collections import Counter
import matplotlib.pyplot as plt
from quality import ROOT

snapshot = json.loads((ROOT / "quality-first.json").read_text())
counts = Counter()
for m, c, reason, n in snapshot["rows"]:
    if c != "excluded":
        counts[m, c] += n
        counts["all", c] += n
fig = plt.figure(figsize=(10, 5.2), facecolor="#f8faf8")


def label(x, y, s, size=11, color="#173c35", weight="normal", ha="left"):
    fig.text(x, y, s, fontsize=size, color=color, weight=weight, ha=ha)


label(0.04, 0.91, "B.4   /   First completed-page audit", 19, weight="bold")
label(
    0.04,
    0.845,
    "Selection occurrences by playback mode  •  Repeated words count each time  •  Pending and silent entries excluded",
    10,
)
colors = ["#177864", "#cf810f", "#ad3941"]
for x, title, color in zip(
    [0.64, 0.81, 0.955], ["Verified", "Uncertain", "Failed"], colors
):
    label(x, 0.75, title, 11, color, "bold", "right")
for j, m in enumerate(["word", "sentence", "paragraph", "all"]):
    y = 0.65 - 0.104 * j
    vals = [counts[m, c] for c in ("verified", "uncertain", "failed")]
    n = sum(vals)
    label(0.04, y, m.capitalize(), 11, weight="bold")
    pos = 0.18
    for x, v, color in zip([0.64, 0.81, 0.955], vals, colors):
        w = 0.285 * v / n
        fig.add_artist(
            plt.Rectangle(
                (pos, y - 0.003), w, 0.031, transform=fig.transFigure, color=color, lw=0
            )
        )
        pos += w
        label(
            x,
            y,
            f"{v:,}  ({v / n:.1%})" if not 0 < v / n < 0.001 else f"{v}  (<0.1%)",
            10,
            color,
            "bold",
            "right",
        )
label(
    0.04,
    0.247,
    "Automated checks measure technical readiness. They do not establish pronunciation accuracy.",
    10,
)
sample = [json.loads(s) for s in (ROOT / "quality-asr.jsonl").read_text().splitlines()]
hits = sum(x[-1] for x in sample)
label(
    0.04,
    0.142,
    f"Spot check   /   {hits} of {len(sample)} automatic cuts matched the normalized transcript exactly",
    12,
    weight="bold",
)
label(
    0.04,
    0.075,
    "Speech recognition can mishear words. A mismatch alone does not establish a bad recording or cut.",
    10,
)
fig.savefig(ROOT / "quality-first.png", dpi=140)
