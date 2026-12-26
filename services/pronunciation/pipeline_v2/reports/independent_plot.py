"""Plot the audited planning inventory, independent of synthesis results."""

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt


def draw(folder):
    data = json.loads((folder / "coverage.json").read_text())
    fig, ax = plt.subplots(figsize=(9.3, 3.5))
    langs = {"ja": "Japanese", "ko": "Korean", "pt": "Portuguese", "ar": "Arabic"}
    total = sum(r["direct"] + r.get("pieces", 0) for r in data.values())
    for i, (code, label) in enumerate(langs.items()):
        row = data[code]
        n = row["direct"]
        extra = row.get("pieces", 0)
        ax.barh(i, n, height=0.6, color="#176d61")
        ax.text(
            n / 2, i, f"{n:,}", color="white", weight="bold", va="center", ha="center"
        )
        if extra:
            ax.barh(i, extra, left=n, height=0.6, color="#f2bd63")
            ax.text(
                n + extra / 2, i, f"{extra:,}", va="center", ha="center", weight="bold"
            )
        ax.text(35500, i, str(row["probe"]), va="center", ha="center")
    ax.set_yticks(range(4), langs.values())
    ax.invert_yaxis()
    ax.set_xticks([])
    ax.set_xlim(0, 38500)
    ax.tick_params(length=0, pad=10)
    ax.spines[:].set_visible(False)
    fig.subplots_adjust(top=0.68, left=0.15, right=0.99, bottom=0.15)
    fig.text(
        0.03,
        0.88,
        "Independent sentence planning  /  frozen Stage 4H catalog",
        weight="bold",
        fontsize=15,
    )
    fig.text(0.15, 0.745, "Single take", color="#176d61", weight="bold")
    fig.text(0.38, 0.745, "Internal SILMA pieces", color="#955904", weight="bold")
    fig.text(0.925, 0.745, "Length probes", ha="center", weight="bold")
    fig.text(
        0.03,
        0.04,
        f"{total:,} spoken sentence IDs before narrator expansion  ·  Probes are a subset  ·  Planned, not generated",
        fontsize=9,
        color="#34505b",
    )
    fig.savefig(folder / "coverage.png", dpi=160)


if __name__ == "__main__":
    draw(Path(sys.argv[1]))
