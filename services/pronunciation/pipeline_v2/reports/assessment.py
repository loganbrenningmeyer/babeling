"""Audit 4D to 4E, distinguishing exact source quarantines from resolved holds."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt


def stream(home, lang):
    checksum = hashlib.sha256()
    with (home / lang / "catalog/plan.jsonl").open("rb") as lines:
        for line in lines:
            checksum.update(line)
            r = json.loads(line)
            yield (
                r["location"],
                (r["source"], r["text"], r["target_sha"]),
                r["status"],
                hashlib.sha256(
                    json.dumps([r["words"], r["narration"]], sort_keys=True).encode()
                ).digest(),
                r["holds"],
            )
    if (
        checksum.hexdigest()
        != json.loads((home / "summary.json").read_text())["languages"][lang][
            "plan_sha"
        ]
    ):
        raise ValueError(lang)


def compare(base, current):
    out = current / "reports"
    fixes = {
        (p["language"], p["location"]): p
        for p in json.loads((out / "source-patches.json").read_text())
        if p["blocked"]
    }
    counts = {}
    blocked = []
    for lang in ["ar", "ja", "ko", "pt"]:
        prior = {
            loc: (key, status, plan) for loc, key, status, plan, _ in stream(base, lang)
        }
        c = counts[lang] = Counter()
        seen = set()
        for loc, key, status, plan, flags in stream(current, lang):
            if loc in seen:
                raise ValueError(loc)
            seen.add(loc)
            if loc not in prior:
                c["added_" + status] += 1
                continue
            old, prev, signature = prior.pop(loc)
            if old != key or (prev == "planned" and signature != plan):
                raise ValueError((lang, loc))
            if prev == status:
                c[status] += 1
            elif (prev, status) == ("held", "planned"):
                c["resolved"] += 1
            elif (prev, status) == ("planned", "held") and flags == [
                "source_corruption"
            ]:
                patch = fixes[lang, loc]
                if (
                    patch["expected_sha256"] != key[2]
                    or not key[1].partition("}")[2].strip()
                ):
                    raise ValueError(loc)
                blocked.append([lang, loc])
                c["quarantined"] += 1
            else:
                raise ValueError((lang, loc, prev, status))
        if prior:
            raise ValueError("missing rows")
    (out / "assessment.json").write_text(
        json.dumps({"counts": counts, "new_quarantines": blocked}, indent=2)
    )
    return counts


def main(base, current):
    counts = compare(base, current)
    print(counts)
    total = sum(counts.values(), Counter())
    fig, ax = plt.subplots(figsize=(9, 3.5))
    ax.axis("off")
    ax.set(xlim=(-25, 154), ylim=(-0.5, 6))
    ax.text(
        -25, 5.45, "Stage 4D → 4E    /    Catalog review", weight="bold", fontsize=15
    )
    ax.text(
        -25,
        4.88,
        "Green shows the share of previous holds cleared for planning. New holds are counted separately.",
        fontsize=10,
    )
    for x, t in [
        (-25, "Language"),
        (0, "Cleared / prior holds"),
        (100, "New holds"),
        (127, "Still held"),
        (154, "Now held"),
    ]:
        ax.text(x, 4.12, t, weight="bold", ha="left" if x <= 0 else "right")
    for i, (name, c) in enumerate(
        zip(
            ["Overall", "Arabic", "Japanese", "Korean", "Portuguese"],
            [total, *counts.values()],
            strict=True,
        )
    ):
        y = 3.52 - i * 0.88
        n = c["held"] + c["resolved"]
        ax.text(-25, y, name, va="center", weight="normal" if i else "bold")
        ax.barh(y, 46, height=0.49, color="#e1e8e7")
        ax.barh(y, 46 * c["resolved"] / max(n, 1), height=0.49, color="#007462")
        for x, t in [
            (72, f"{c['resolved']} / {n}"),
            (100, c["quarantined"]),
            (127, c["held"]),
            (154, c["held"] + c["quarantined"] + c["added_held"]),
        ]:
            ax.text(
                x,
                y,
                str(t),
                va="center",
                ha="right",
                color="#b5421e" if x == 100 and t else "#192f39",
            )
    fig.tight_layout()
    fig.savefig(current / "reports/assessment.png", dpi=170)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
