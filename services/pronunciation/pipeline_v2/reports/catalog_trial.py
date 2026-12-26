"""Summarize final passage/voice outcomes, excluding superseded attempts."""

import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt


def chart(folder):
    with (folder / "results.csv").open() as f:
        rows = list(csv.DictReader(f))
    fig, ax = plt.subplots(figsize=(9, 4.7))
    labels = []
    for group in ("Long", "Joined"):
        for lang, name in (
            ("ja", "Japanese"),
            ("ko", "Korean"),
            ("pt", "Portuguese"),
            ("ar", "Arabic"),
        ):
            parts = [
                r
                for r in rows
                if r["language"] == lang and r["category"].startswith(group)
            ]
            if not parts:
                continue
            held = sum(r["status"] == "Quarantined" for r in parts)
            flags = sum(r["status"] == "Review" and bool(r["flags"]) for r in parts)
            start = 0
            for n, color, key in zip(
                (len(parts) - held - flags, flags, held),
                ("#14776c", "#fac155", "#b84338"),
                ("Screen clear", "Check transcript", "Quarantined"),
            ):
                ax.barh(
                    len(labels),
                    n,
                    left=start,
                    height=0.62,
                    color=color,
                    label=key if not labels else None,
                )
                if n:
                    ax.text(
                        start + n / 2,
                        len(labels),
                        str(n),
                        ha="center",
                        va="center",
                        color="#222" if color == "#fac155" else "white",
                        weight="bold",
                        fontsize=9,
                    )
                start += n
            labels.append(f"{group}  ·  {name}  ({len(parts)})")
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.set_xticks([])
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=10)
    fig.text(
        0.04,
        0.91,
        "V2 catalog rehearsal   /   GPU results",
        size=17,
        weight="bold",
        color="#143b35",
    )
    fig.text(
        0.04,
        0.84,
        f"{len(rows)} passage and voice pairs   •   Final takes only   •   Automated screening, not listening scores",
        size=10,
    )
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.43, -0.04), frameon=False)
    fig.subplots_adjust(top=0.8, left=0.26, right=0.96, bottom=0.14)
    fig.savefig(folder / "screen.png", dpi=165)


if __name__ == "__main__":
    chart(Path(sys.argv[1]))
