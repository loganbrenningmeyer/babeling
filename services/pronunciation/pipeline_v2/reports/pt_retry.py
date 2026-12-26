"""Plot measured audio length, pairing the same prompts and seeds."""

import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt


def chart(folder):
    with (folder / "results.csv").open() as f:
        rows = list(csv.DictReader(f))
    fig, ax = plt.subplots(figsize=(9, 4.9))
    labels = []
    for i, (old, new) in enumerate(zip(rows[::2], rows[1::2], strict=True)):
        name, pg, *_ = old["source"].split(":")
        name = {"alice-in-wonderland": "Alice", "die-verwandlung": "Metamorphosis"}.get(
            name, name.title()
        )
        labels.append(f"{name}  ·  p. {pg}  ·  {old['voice'][-2:]}")
        a, b = float(old["seconds"]), float(new["seconds"])
        ax.barh(i, a, color="#bfcfcf", height=0.53)
        ax.barh(i, b - a, left=a, color="#127368", height=0.53)
        ax.text(b + 1, i, f"{b:.1f} s", va="center", fontsize=9)
    ax.axvline(a, color="#586c71", lw=1, ls="--")
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlim(0, 105)
    ax.invert_yaxis()
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=8)
    fig.text(
        0.035,
        0.915,
        "Portuguese   /   Recorded duration by passage and voice",
        size=16,
        weight="bold",
        color="#123831",
    )
    fig.text(0.035, 0.84, "575 tokens  ·  all 8 stopped at 45.92 s", color="#455b61")
    fig.text(0.49, 0.84, "1,280 tokens  ·  additional audio in green", color="#127368")
    ax.set_xlabel(
        "Audio duration (seconds)   ·   Same prompt, voice and seed", labelpad=8
    )
    fig.subplots_adjust(top=0.8, left=0.3, right=0.97, bottom=0.15)
    fig.savefig(folder / "comparison.png", dpi=160)


if __name__ == "__main__":
    chart(Path(sys.argv[1]))
