"""Plot source availability in the frozen migration, without double-counting revisions."""

import json
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt

os.umask(0o077)
folder = Path(sys.argv[1])
report = json.loads((folder / "report.json").read_text())
plans = report["plans"]
fig = plt.figure(figsize=(10, 5.3), facecolor="#f8f8f4")


def label(x, y, t, size=11, color="#173831", **kw):
    fig.text(x, y, t, fontsize=size, color=color, va="center", **kw)


label(0.05, 0.925, "Existing catalog  /  Source eligibility", 20, weight="bold")
label(
    0.05,
    0.85,
    "Each reader unit counts once per narrator. Higher eligibility means more audio can be rendered.",
    11,
)
for x, t in [
    (0.05, "Reader unit"),
    (0.566, "Eligible"),
    (0.716, "Pending"),
    (0.862, "Total"),
    (0.954, "Eligible %"),
]:
    label(x, 0.74, t, 10, "#566461", ha="left" if x < 0.1 else "right")
for i, kind in enumerate(["word", "sentence", "paragraph"]):
    y = 0.65 - i * 0.119
    total = sum(n for k, n in plans.items() if k.startswith(kind))
    good = sum(
        n for k, n in plans.items() if k.startswith(kind) and k.endswith(".ready")
    )
    label(0.05, y, kind.title(), 12, weight="bold")
    a = fig.add_axes([0.193, y - 0.018, 0.251, 0.036])
    a.barh(0, total, color="#e9b75b")
    a.barh(0, good, color="#147762")
    a.set_xlim(0, total)
    a.axis("off")
    for x, t in [
        (0.566, f"{good:,}"),
        (0.716, f"{total - good:,}"),
        (0.862, f"{total:,}"),
        (0.954, f"{good / total:.1%}"),
    ]:
        label(
            x,
            y,
            t,
            12,
            "#147762" if x == 0.566 else "#935314" if x == 0.716 else "#173831",
            ha="right",
        )
label(0.05, 0.277, "Eligible sentences", 12, weight="bold")
label(
    0.307,
    0.277,
    f"{plans['sentence.direct.ready']:,} whole recordings    +    {plans['sentence.extract.ready']:,} verified extracts",
    12,
)
label(0.05, 0.196, "Pending sentences", 12, weight="bold")
n = plans["sentence.extract.alignment_pending"]
other = (
    sum(
        v
        for k, v in plans.items()
        if k.startswith("sentence") and not k.endswith(".ready")
    )
    - n
)
label(
    0.307,
    0.196,
    f"{n:,} awaiting alignment    +    {other:,} other unresolved cases",
    12,
)
label(
    0.05,
    0.083,
    "V1 shadow snapshot   /   Coverage measures source availability. Listening accuracy and publication are separate.",
    10,
    "#566461",
)
fig.savefig(folder / "coverage.png", dpi=160)
