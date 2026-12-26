import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

root = (
    Path(__file__).resolve().parents[3]
    / "outputs/audio-registry/consolidated/processed/mfa345"
)
rows = list(csv.DictReader((root / "decisions.csv").open()))
probe = list(csv.DictReader((root / "onsets.csv").open()))
fig = plt.figure(figsize=(10, 5.2), facecolor="#faf9f4")


def text(x, y, s, size=11, c="#173f39", w="normal", ha="left"):
    fig.text(x, y, s, fontsize=size, color=c, weight=w, ha=ha)


text(0.045, 0.91, "Word timing and sentence isolation", 20, w="bold")
text(
    0.045,
    0.84,
    "Same recordings   /   184 page–narrator combinations   /   5 languages",
    11,
)
colors = ["#536481", "#00796a"]
for n, (hdr, unit) in enumerate(
    [
        ("Post-pause timing", "Median distance to nearest start · lower is better"),
        (
            "Verified sentence selections",
            "Share passing technical checks · higher is better",
        ),
    ]
):
    x = 0.045 + 0.49 * n
    text(x, 0.72, hdr, 14, w="bold")
    text(x, 0.665, unit, 9)
    ss = [r for r in rows if r["mode"] == "sentence" and r["baseline"] != "excluded"]
    for i, model in enumerate(
        ["Whisper Base" if n == 0 else "B.4 baseline", "MFA 3.4.5"]
    ):
        y = 0.55 - i * 0.14
        text(x, y, model, 10, colors[i], "bold")
        if not n:
            val = np.median([float(r[["base_ms", "mfa_ms"][i]]) for r in probe])
            label = f"{val:.0f} ms"
        else:
            total = sum(r[["baseline", "mfa"][i]] == "verified" for r in ss)
            val = 100 * total / len(ss)
            label = f"{total:,} / {len(ss):,}   ({val:.1f}%)"
        text(x + 0.41, y, label, 10, colors[i], "bold", "right")
        for k, c in [(1, "#e4e6e2"), (val / 100, colors[i])]:
            fig.add_artist(
                plt.Rectangle(
                    (x, y - 0.055),
                    0.41 * k,
                    0.033,
                    transform=fig.transFigure,
                    color=c,
                    lw=0,
                )
            )
gains = sum(r["baseline"] == "uncertain" and r["mfa"] == "verified" for r in ss)
loss = sum(r["baseline"] == "verified" and r["mfa"] != "verified" for r in ss)
text(
    0.045,
    0.24,
    f"{len(probe)} speech returns in {len({r['master'] for r in probe})} recordings",
    11,
    w="bold",
)
text(0.535, 0.24, f"{gains:,} gained verification   /   {loss:,} lost it", 11, w="bold")
text(
    0.045,
    0.135,
    "Pause exits approximate speech onset. They do not identify the correct word or measure continuous speech.",
    10,
)
text(
    0.045,
    0.078,
    "B.4 uses Whisper Base with prior rechecks and approved cuts. The page sample is predominantly German.",
    10,
)
fig.savefig(root / "comparison.png", dpi=160)
