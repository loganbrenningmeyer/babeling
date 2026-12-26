"""Compare the same catalog locations across two offline builds."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt


def records(home, lang):
    with (home / lang / "catalog" / "plan.jsonl").open() as stream:
        for line in stream:
            r = json.loads(line)
            signature = (
                hashlib.sha256(
                    json.dumps([r["narration"], r["words"]], sort_keys=True).encode()
                ).digest()
                if r["status"] == "planned"
                else None
            )
            yield (
                r["location"],
                (r["text"], r["source"], r["target_sha"]),
                r["status"],
                signature,
            )


def compare(base, current):
    report = {}
    for lang in ("ar", "ja", "ko", "pt"):
        prior = {}
        for loc, key, status, signature in records(base, lang):
            if loc in prior:
                raise ValueError(loc)
            prior[loc] = (key, status, signature)
        counts = Counter()
        seen = set()
        for loc, key, status, signature in records(current, lang):
            if loc in seen:
                raise ValueError(loc)
            seen.add(loc)
            if loc not in prior:
                counts["added_" + status] += 1
                continue
            old, prev, original = prior.pop(loc)
            if original and original != signature:
                raise ValueError(("planned audio changed", lang, loc))
            if old != key or (prev != status and (prev, status) != ("held", "planned")):
                raise ValueError((lang, loc, prev, status))
            counts["resolved" if prev != status else status] += 1
        if prior:
            raise ValueError(f"{lang} lost {len(prior)} locations")
        report[lang] = counts
    return report


def main(base, current):
    report = compare(base, current)
    out = current / "reports"
    out.mkdir(exist_ok=True)
    (out / "reconciliation.json").write_text(json.dumps(report, indent=2))
    rows = [sum(report.values(), Counter()), *report.values()]
    print(report)
    fig, ax = plt.subplots(figsize=(9, 3.4))
    ax.axis("off")
    ax.set(xlim=(-25, 139), ylim=(-0.6, 5.9))
    ax.text(
        -25,
        5.36,
        f"{base.parent.name.replace('stage', 'Stage ').upper()} → {current.parent.name[5:].upper()}   /   Previously held catalog rows",
        weight="bold",
        fontsize=15,
    )
    ax.text(
        -25,
        4.82,
        "Share cleared for planning   •   Higher is better   •   Counts exclude newly added text",
        fontsize=10,
    )
    for x, title, color in [
        (0, "Cleared", "#007462"),
        (62, "Still held", "#9a5504"),
        (139, "Cleared / baseline", "#314154"),
    ]:
        ax.text(
            x,
            4.25,
            title,
            color=color,
            ha="right" if x == 139 else "left",
            weight="bold",
        )
    for i, (name, r) in enumerate(
        zip(
            ["Overall", "Arabic", "Japanese", "Korean", "Portuguese"], rows, strict=True
        )
    ):
        n = r["resolved"] + r["held"]
        p = 100 * r["resolved"] / n if n else 0
        y = 3.6 - i * 0.84
        ax.text(-25, y, name, va="center", weight="bold" if not i else "normal")
        if n:
            ax.barh(y, p, height=0.53, color="#007462")
            ax.barh(y, 100 - p, left=p, height=0.53, color="#ffce8a")
            if p > 12:
                ax.text(2, y, f"{p:.1f}%", va="center", color="white")
            if p < 94:
                ax.text(99, y, str(r["held"]), va="center", ha="right")
        ax.text(139, y, f"{r['resolved']:,} / {n:,}", ha="right", va="center")
    fig.tight_layout()
    fig.savefig(out / "reconciliation.png", dpi=170)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
