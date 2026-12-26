"""Plot transcript similarity by prompt on each language's own length axis."""

import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from trial_report import NAMES


def plot(folder):
    with (folder / "results.csv").open() as f:
        rows = list(csv.DictReader(f))
    fig, axes = plt.subplots(2, 2, figsize=(11.6, 7.4), sharey=True)
    fig.subplots_adjust(
        left=0.078, right=0.955, top=0.795, bottom=0.155, hspace=0.63, wspace=0.18
    )
    fig.text(
        0.04,
        0.93,
        "GPU rehearsal   /   Whole narration prompts",
        fontsize=19,
        weight="bold",
        color="#123930",
    )
    fig.text(
        0.04,
        0.88,
        "Whisper Small transcript similarity (%) by spoken prompt length. Higher means closer text, not proof of correct speech.",
        fontsize=10.5,
    )
    for ax, lang in zip(axes.flat, ("ar", "ja", "ko", "pt"), strict=True):
        data = [r for r in rows if r["lang"] == lang]
        good = [r for r in data if not r["rejection"]]
        if not data:
            ax.axis("off")
            continue
        voices = sorted({r["voice"] for r in data})
        for v, c, m in zip(voices, ("#087a69", "#915baf"), ("o", "^"), strict=True):
            vs = [r for r in good if r["voice"] == v]
            label = v.replace("arSilma", "").split("-")[:2]
            ax.scatter(
                [int(r["characters"]) for r in vs],
                [float(r["reading_similarity"]) * 100 for r in vs],
                s=40,
                alpha=0.82,
                marker=m,
                color=c,
                label="-".join(label),
            )
        limit = {"ar": 120, "ko": 256, "pt": 256, "ja": 135}[lang]
        ax.axvline(limit, linestyle="--", color="#b78a45", linewidth=1.35)
        ax.set_title(
            f"{NAMES[lang]}   ·   {len(good)}/{len(data)} passed audio checks",
            fontsize=11,
            loc="left",
            weight="bold",
        )
        ax.legend(loc="lower left", ncol=2, fontsize=9, frameon=False)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
        ax.set_xlim(0, 1.07 * max(limit, max(int(r["characters"]) for r in data)))
        ax.set_ylim(
            max(
                0, min(50, min(float(r["reading_similarity"]) * 100 for r in rows) - 18)
            ),
            104,
        )
        ax.set_xlabel("Spoken characters", fontsize=9)
        ax.grid(axis="y", alpha=0.25)
        ax.tick_params(length=0, pad=5, labelsize=9)
        ax.spines[:].set_visible(False)
    fig.text(
        0.04,
        0.063,
        "Dashed line = V1 character limit. Points show clips passing waveform checks. Repeated lengths can overlap.",
        fontsize=10,
    )
    fig.text(
        0.04,
        0.026,
        "Both voices per prompt. Denominator includes retries. Japanese uses kana readings. Other languages use normalized text.",
        fontsize=9,
    )
    fig.savefig(folder / "rehearsal.png", dpi=165)


if __name__ == "__main__":
    plot(Path(sys.argv[1]))
