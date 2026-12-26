"""Show distinct review tasks separately from translation coverage."""

import csv
import sys
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt


def chart(folder):
    with (folder / "text-review.csv").open() as f:
        tasks = Counter(r["task"] for r in csv.DictReader(f))
    with (folder / "missing.csv").open() as f:
        missing = Counter(r["book"] for r in csv.DictReader(f))
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.3))
    for ax, data, title, color in [
        (
            axes[0],
            [
                (name, tasks[k])
                for name, k in [
                    ("Japanese readings", "Check Japanese reading"),
                    ("Internal boundaries", "internal boundary"),
                    ("Arabic clause breaks", "Find Arabic clause break"),
                ]
            ],
            f"{tasks.total()} text review tasks",
            "#176a60",
        ),
        (
            axes[1],
            [
                (name, missing[k])
                for name, k in [
                    ("Tour du monde", "tour-du-monde"),
                    ("Novelle per un anno", "novelle-per-un-anno"),
                    ("Sherlock Holmes", "sherlock-holmes"),
                ]
            ],
            f"{missing.total()} Portuguese pages missing",
            "#a55824",
        ),
    ]:
        ax.set_title(title, loc="left", weight="bold", pad=14, fontsize=12)
        for i, (label, n) in enumerate(data):
            ax.barh(i, n, height=0.28, color=color)
            ax.text(0, i - 0.25, label, fontsize=10, va="bottom")
            ax.text(
                n + 0.025 * max(v for _, v in data),
                i,
                str(n),
                va="center",
                weight="bold",
            )
        ax.set_ylim(2.4, -0.65)
        ax.set_xlim(0, 1.2 * max(v for _, v in data))
        ax.axis("off")
    fig.subplots_adjust(left=0.04, right=0.97, bottom=0.17, top=0.81, wspace=0.22)
    fig.text(
        0.04,
        0.065,
        "Stage 4G review packets   •   Live Portuguese source scan, 1,936 expected pages   •   Lower is better",
        fontsize=9,
        color="#415661",
    )
    fig.savefig(folder / "holds.png", dpi=170)


if __name__ == "__main__":
    chart(Path(sys.argv[1]))
