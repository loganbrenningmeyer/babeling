"""Plot unique occurrence counts by routing outcome for one Stage 2A run."""

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt


def plot(folder):
    data = json.loads((folder / "summary.json").read_text())["languages"]
    fig = plt.figure(figsize=(11, 5))
    navy = "#163841"
    fig.text(
        0.04,
        0.9,
        "Narration length and model limits",
        fontsize=19,
        weight="bold",
        color=navy,
    )
    fig.text(
        0.04,
        0.831,
        "Stage 2A  /  Spoken characters after text checks  •  Each prompt occurrence counted once across voices",
        fontsize=11,
    )
    ax = fig.add_axes([0.195, 0.245, 0.35, 0.45])
    for i, (lang, name) in enumerate(
        [("ar", "Arabic"), ("ja", "Japanese"), ("ko", "Korean"), ("pt", "Portuguese *")]
    ):
        d = data[lang]
        c = d["counts"]
        p = d["screened_characters"]
        n = sum(
            c.get(k, 0) for k in ["baseline", "long_probe", "edge_probe", "limit_hold"]
        )
        y = 0.637 - i * 0.115
        fig.text(0.04, y, name, fontsize=11, weight="bold", color=navy)
        fig.text(0.04, y - 0.037, f"n = {n:,}", fontsize=10, color="#556574")
        for offset, key, col in [(-0.16, "50", "#99b7c6"), (0.16, "95", "#107667")]:
            ax.barh(i + offset, p[key], 0.27, color=col)
            ax.text(
                (d["old_limit"] if 0 <= d["old_limit"] - p[key] < 35 else p[key]) + 4,
                i + offset,
                str(p[key]),
                va="center",
                fontsize=10,
            )
        ax.plot(
            [d["old_limit"]] * 2, [i - 0.34, i + 0.34], color="#ba610d", linewidth=2
        )
        for x, v in zip(
            [0.625, 0.72, 0.835, 0.943],
            [
                p["100"],
                c.get("long_probe", 0),
                c.get("edge_probe", 0),
                c.get("limit_hold", 0),
            ],
            strict=True,
        ):
            fig.text(x, y - 0.012, f"{v:,}", ha="right", fontsize=12, color=navy)
    for x, label in zip(
        [0.625, 0.72, 0.835, 0.943],
        ["Max chars", "Long", "Near cap", "Blocked"],
        strict=True,
    ):
        fig.text(x, 0.725, label, ha="right", weight="bold", fontsize=10)
    ax.set(xlim=(0, 335), ylim=(3.46, -0.46))
    ax.axis("off")
    for x, t, c in [
        (0.195, "Median", "#548499"),
        (0.286, "95th percentile", "#107667"),
        (0.431, "V1 limit", "#ba610d"),
    ]:
        fig.text(x, 0.725, t, color=c, weight="bold", fontsize=10)
    fig.text(
        0.04,
        0.143,
        "Long and near-cap prompts need testing. Blocked means at least one narrator exceeds the modeled budget.",
        fontsize=10,
    )
    caveat = (
        "Portuguese coverage is partial. " if not data["pt"]["catalog_complete"] else ""
    )
    held = data["ja"]["counts"].get("held_draft_above_legacy", 0)
    fig.text(
        0.04,
        0.08,
        f"* {caveat}Held drafts are excluded, including {held:,} Japanese drafts over the V1 limit.",
        fontsize=10,
    )
    fig.savefig(folder.parent / (folder.name + "-lengths.png"), dpi=160)


if __name__ == "__main__":
    plot(Path(sys.argv[1]))
