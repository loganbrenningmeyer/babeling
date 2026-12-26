"""Plot durations against the actual prompt-specific Qwen rejection threshold."""

import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


def draw(home):
    with (home / "results.csv").open() as f:
        rows = list(csv.DictReader(f))
    fig, axes = plt.subplots(1, 3, figsize=(11, 4.7), sharey=True)
    fig.subplots_adjust(top=0.71, bottom=0.23, left=0.075, right=0.98, wspace=0.14)
    fig.text(
        0.04,
        0.91,
        "Qwen whole sentences   /   Time used before cutoff",
        fontsize=17,
        color="#183e39",
        weight="bold",
    )
    fig.text(
        0.04,
        0.84,
        "Each point is one take. Lower values leave more time for the ending. The first length in each panel is the prior control.",
        fontsize=10,
    )
    for ax, lang, label in zip(
        axes,
        ["ja", "ko", "pt"],
        ["Japanese", "Korean", "Brazilian Portuguese"],
        strict=True,
    ):
        group = [r for r in rows if r["lang"] == lang]
        lengths = sorted({int(r["characters"]) for r in group})
        ax.set_xticks(range(len(lengths)), lengths)
        ax.set_xlim(-0.6, len(lengths) - 0.4)
        ax.set_ylim(0, 108)
        ax.set_title(label, fontsize=12, weight="bold")
        ax.set_xlabel("Prompt characters")
        ax.axhline(100, color="#ad4931", ls="--", lw=1.3)
        ax.axvspan(-0.5, 0.5, color="#ebf1f0")
        ax.grid(axis="y", alpha=0.2)
        ax.spines[:].set_visible(False)
        for r in group:
            f = "-f" in r["voice"]
            x = lengths.index(int(r["characters"])) + (-0.11 if f else 0.11)
            y = 100 * float(r["seconds"]) / float(r["budget_seconds"])
            ax.scatter(
                x,
                y,
                marker="x" if r["rejection"] else ("o" if f else "^"),
                color="#b44025" if r["rejection"] else ("#087d70" if f else "#815ab1"),
                s=40,
                zorder=3,
            )
    axes[0].set_ylabel("Duration / rejection threshold (%)")
    markers = [
        ("o", "#087d70", "Female voice"),
        ("^", "#815ab1", "Male voice"),
        ("x", "#b44025", "Rejected take"),
    ]
    fig.legend(
        handles=[
            Line2D([], [], ls="", marker=m, color=c, label=l)
            for m, c, l in markers
            if m != "x" or any(r["rejection"] for r in rows)
        ],
        loc="lower left",
        bbox_to_anchor=(0.04, 0.02),
        ncol=3,
        frameon=False,
    )
    fig.text(
        0.96,
        0.06,
        f"{len(rows)} takes · dashed line = rejection threshold",
        ha="right",
        fontsize=9,
    )
    fig.savefig(home / "limits.png", dpi=155)


if __name__ == "__main__":
    draw(Path(sys.argv[1]))
