"""Compare occurrence and distinct request counts within the staged subset."""

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt


def plot(folder):
    summary = json.loads((folder / "summary.json").read_text())
    fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.5))
    fig.subplots_adjust(left=0.135, right=0.94, bottom=0.22, top=0.69, wspace=0.55)
    fig.text(
        0.04,
        0.90,
        "Stage 2B   /   Repeated requests in the V2 plan",
        weight="bold",
        fontsize=17,
        color="#153c3c",
    )
    fig.text(
        0.04,
        0.815,
        "Gray = eligible occurrences      Green = distinct requests for the same voice and reading",
        fontsize=11,
    )
    for ax, kind, title in zip(
        axes, ["word", "passage"], ["Standalone words", "Narration"], strict=True
    ):
        langs = list(summary["catalog_complete"])
        ax.set_title(title, loc="left", fontsize=12, weight="bold")
        for i, l in enumerate(langs):
            rows = [
                r for r in summary["counts"] if r["lang"] == l and r["kind"] == kind
            ]
            for key, dy, c in [
                ("occurrences", -0.17, "#98acbe"),
                ("requests", 0.17, "#147a6c"),
            ]:
                n = sum(r[key] for r in rows)
                ax.barh(i + dy, n, 0.275, color=c)
                ax.text(n, i + dy, f"  {n:,}", va="center", fontsize=10)
        ax.set_yticks(
            range(len(langs)),
            [
                {"ar": "Arabic", "ko": "Korean", "pt": "Portuguese", "ja": "Japanese"}[
                    l
                ]
                + (" *" if not summary["catalog_complete"][l] else "")
                for l in langs
            ],
        )
        ax.invert_yaxis()
        ax.set_xlim(right=ax.get_xlim()[1] * 1.24)
        ax.tick_params(length=0)
        ax.set_xticks([])
        ax.spines[:].set_visible(False)
    totals = [sum(r[k] for r in summary["counts"]) for k in ("occurrences", "requests")]
    fig.text(
        0.04,
        0.125,
        f"{totals[0]:,} occurrences map to {totals[1]:,} distinct requests. Counts include both narrators.",
        fontsize=11,
        weight="bold",
    )
    fig.text(
        0.04,
        0.055,
        "* Partial catalog. Excludes held requests and length probes. This measures repetition, not savings over V1.",
        fontsize=10,
    )
    fig.savefig(folder.parent / (folder.name + "-requests.png"), dpi=160)


if __name__ == "__main__":
    plot(Path(sys.argv[1]))
