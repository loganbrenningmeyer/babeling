"""Offline before-and-after decisions and coverage report."""

import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt


def build(out):
    rows = list(map(json.loads, (out / "decisions.jsonl").read_text().splitlines()))
    gaps = json.loads((out / "coverage.json").read_text())
    counts = Counter(r["action"] for r in rows)
    lost = {
        (r["lang"], r["lemma"], r["pos"], r["gloss_lang"])
        for r in gaps
        if not r["after"]
    }
    for r in rows:
        r["lost"] = (r["lang"], r["lemma"], r["pos"], r["gloss_lang"]) in lost
    focused = [r for r in rows if r.get("targeted")]
    if focused:
        lookup = {
            x["id"]: x["remaining"]
            for x in json.loads((out / "targeted.json").read_text())
        }
        for r in focused:
            r["remaining"] = lookup[
                f"{r['gloss_lang']}:{r['source_id']}:{r['ordinal']}"
            ]
        values = [
            sum(x["action"] == "replace" for x in focused),
            sum(x["action"] == "suppress" and bool(x["remaining"]) for x in focused),
            sum(x["action"] == "suppress" and not x["remaining"] for x in focused),
        ]
        fig, ax = plt.subplots(figsize=(8.3, 2.55))
        fig.subplots_adjust(left=0.36, right=0.92, bottom=0.08, top=0.69)
        fig.text(
            0.025,
            0.84,
            f"Targeted review  /  {len(focused)} previously unresolved senses",
            fontsize=15,
            weight="bold",
            color="#182c44",
        )
        fig.text(
            0.025,
            0.735,
            "Results from the local V3 candidate, by sense and reference language",
            color="#475c78",
            fontsize=10,
        )
        bars = ax.barh(
            [
                "Gloss rewritten",
                "Removed · other senses available",
                "Removed · no lookup left",
            ],
            values,
            color=["#00796b", "#475c78", "#b75b28"],
            height=0.59,
        )
        ax.bar_label(bars, padding=6)
        ax.invert_yaxis()
        ax.set_xticks([])
        ax.tick_params(length=0, pad=8)
        ax.spines[:].set_visible(False)
        fig.savefig(out / "targeted.png", dpi=170)
        plt.close(fig)
    rows.sort(
        key=lambda r: (
            r["lemma"] not in ("liberté", "prépa", "tailard", "wi"),
            r["action"] != "review",
            r["lemma"],
        )
    )
    fig, ax = plt.subplots(figsize=(8.9, 3.3))
    fig.subplots_adjust(left=0.245, right=0.90, top=0.71, bottom=0.19)
    fig.text(
        0.035,
        0.87,
        "V3 repair candidate   /   Decisions on flagged senses",
        size=15,
        color="#182c44",
        weight="bold",
    )
    fig.text(
        0.035,
        0.775,
        f"{len(rows):,} flagged senses · One decision per sense · Counts do not measure accuracy",
        size=10,
        color="#475c78",
    )
    vals = [counts[k] for k in ["replace", "suppress", "review", "keep"]]
    bars = ax.barh(
        ["Replace gloss", "Suppress sense", "Unresolved", "Keep original"],
        vals,
        color=["#00796b", "#b75b28", "#947428", "#475c78"],
        height=0.62,
    )
    ax.bar_label(bars, labels=[f"{v:,}" for v in vals], padding=6)
    ax.invert_yaxis()
    ax.spines[:].set_visible(False)
    ax.set_xticks([])
    ax.tick_params(length=0, pad=8)
    fig.text(
        0.035,
        0.055,
        f"Coverage check  ·  {len(gaps)} direct entries lost their last sense for that part of speech. {len(lost)} had no same-language lookup left.",
        size=9,
        color="#475c78",
    )
    fig.savefig(out / "repairs.png", dpi=165)
    plt.close(fig)
    page = Path(__file__).with_suffix(".html").read_text()
    (out / "index.html").write_text(
        page.replace(
            "ROWS_DATA", json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
        )
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
