"""Group related holds for comparison. Group membership never grants approval."""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path


def packets(home):
    out = home / "reports"
    with (out / "triage.csv").open() as f:
        rows = list(csv.DictReader(f))
    groups = defaultdict(list)
    for r in rows:
        task = r["priority"]
        loc = r["location"]
        text = r["target"]
        if task.startswith("Japanese"):
            terms = sorted(
                {w for i, w in json.loads(r["detail"]) if text.startswith(w, i)}
            )
            issue = " / ".join(terms) or loc
            task = "Check Japanese reading"
        elif task == "neighbor boundary":
            issue = min([loc, *json.loads(r["neighbor text"])])
            task = "Check joined context"
        elif task == "long whole take":
            task = "Rehearse whole take"
            issue = loc
        elif task == "reading" and "long_prompt" in r["detail"]:
            task = "Find Arabic clause break"
            issue = loc
        else:
            issue = loc
        groups[task, r["language"], issue].append(r)
    ordered = sorted(
        groups.items(), key=lambda kv: (kv[0][0] != "source repair", -len(kv[1]), kv[0])
    )
    assert (
        sum(len(g) for _, g in ordered)
        == json.loads((home / "summary.json").read_text())["held_rows"]
    )
    with (out / "review-packets.csv").open("w", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "task",
                "language",
                "focus",
                "rows",
                "locations",
                "text by location",
                "source by location",
                "linked neighbors",
                "decision",
                "notes",
            ]
        )
        for (task, lang, focus), g in ordered:
            writer.writerow(
                [
                    task,
                    lang,
                    focus,
                    len(g),
                    *[
                        "\n".join(r[k] for r in g)
                        for k in ("location", "target", "source", "neighbor text")
                    ],
                    "",
                    "",
                ]
            )
    print(len(ordered), "packets", len(rows), "holds")


if __name__ == "__main__":
    packets(Path(sys.argv[1]))
