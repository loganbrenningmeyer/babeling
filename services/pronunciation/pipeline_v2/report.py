"""Build a matched comparison from four immutable Stage 1B directories."""

import csv
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt


def report(paths):
    out = paths[0].parents[2] / "stage1b-report"
    out.mkdir(exist_ok=True)
    data = {}
    for path in paths:
        d = json.loads((path / "summary.json").read_text())
        if d["stage"] != "1B" or d["language"] in data:
            raise ValueError("Expected distinct Stage 1B languages")
        data[d["language"]] = (path, d)
    names = {"ar": "Arabic", "ja": "Japanese", "ko": "Korean", "pt": "Portuguese"}
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.7))
    fig.subplots_adjust(left=0.135, right=0.95, bottom=0.22, top=0.71, wspace=0.51)
    fig.text(
        0.035,
        0.91,
        "Narration planning  /  Stage 1B",
        fontsize=19,
        weight="bold",
        color="#143d3f",
    )
    fig.text(
        0.035,
        0.84,
        "Translation rows on matched inputs   •   Counts measure rule changes, not linguistic accuracy.",
        fontsize=11,
    )
    with (out / "comparison.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        for i, (lang, name) in enumerate(names.items()):
            path, d = data[lang]
            with (path / "comparison.csv").open() as src:
                rows = csv.reader(src)
                header = next(rows)
                if not i:
                    writer.writerow(["lang", "snapshot", *header])
                writer.writerows([lang, path.name, *row] for row in rows)
    for ax, (keys, label, legend) in zip(
        axes,
        [
            (
                ("v1_multipart", "v2_multipart"),
                "Rows with multiple narration parts",
                "V1   /   V2   ·   either direction can be valid",
            ),
            (
                ("flagged_before", "flagged_after"),
                "Internal boundary flags",
                "Stage 1A   /   1B   ·   fewer to review",
            ),
        ],
        strict=True,
    ):
        ax.set_title(label, loc="left", weight="bold", fontsize=12, pad=22)
        ax.text(0, 1.02, legend, transform=ax.transAxes, fontsize=10, color="#46555c")
        labels = []
        for i, (lang, name) in enumerate(names.items()):
            _, d = data[lang]
            c = d["comparison"]
            labels.append(
                name
                + (" *" if d["missing_pages"] else "")
                + f"\nn = {c['same_input_rows']:,}"
            )
            for k, offset, color in zip(
                keys, [-0.17, 0.17], ["#94a3b8", "#087f74"], strict=True
            ):
                n = c[k]
                ax.barh(i + offset, n, 0.29, color=color)
                ax.text(
                    n + max(1, ax.get_xlim()[1] * 0.017),
                    i + offset,
                    f"{n:,}",
                    va="center",
                    fontsize=10,
                )
        ax.set_yticks(range(4), labels)
        ax.set_xlim(
            0, max(data[l][1]["comparison"][k] for l in names for k in keys) * 1.21
        )
        ax.invert_yaxis()
        ax.set_xticks([])
        ax.tick_params(length=0, labelsize=10)
        ax.spines[:].set_visible(False)
    fig.text(
        0.035,
        0.105,
        "Gray = baseline     Green = revised      •      n = rows with comparable passage plans.     * Portuguese catalog is partial.",
        fontsize=10,
    )
    fig.text(
        0.035,
        0.045,
        "A single proposed passage can still be held for length, readings or other checks. No audio was generated.",
        fontsize=10,
    )
    fig.savefig(out / "comparison.png", dpi=155)
    print(out)


if __name__ == "__main__":
    report(list(map(Path, sys.argv[1:])))
