"""Create independent review packets from the frozen Stage 4 inventory."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path


def triage(home):
    out = home / "reports"
    out.mkdir(exist_ok=True)
    manifest = json.loads((home / "summary.json").read_text())
    counts = Counter()
    with (out / "triage.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "language",
                "location",
                "priority",
                "detail",
                "target",
                "source",
                "neighbor text",
            ]
        )
        for lang in manifest["languages"]:
            folder = home / lang / "catalog"
            review = list(
                map(json.loads, (folder / "review.jsonl").read_text().splitlines())
            )
            wanted = {loc for r in review for loc in r["neighbors"]}
            neighbors = {
                r["location"]: r["text"]
                for r in map(
                    json.loads, (folder / "plan.jsonl").read_text().splitlines()
                )
                if r["location"] in wanted
            }
            for r in review:
                flags = set(r["flags"])
                if "source_corruption" in flags:
                    reason = "source repair"
                elif "contextual_reading_review" in flags:
                    issues = [x[1] for x in r["evidence"]]
                    if any(
                        x.startswith(("invalid Luna", "pending Luna")) for x in issues
                    ):
                        reason = "Japanese reading response"
                    elif "manual passage review" in issues:
                        reason = "Japanese passage"
                    else:
                        reason = "Japanese word reading"
                elif "check_neighbor" in flags:
                    reason = "neighbor boundary"
                elif "check_internal_boundary" in flags:
                    reason = "internal boundary"
                elif "monitored_whole" in flags:
                    reason = "long whole take"
                else:
                    reason = "reading"
                counts[reason] += 1
                writer.writerow(
                    [
                        lang,
                        r["location"],
                        reason,
                        json.dumps(
                            r["evidence"]
                            if "contextual_reading_review" in flags
                            else r["flags"],
                            ensure_ascii=False,
                        ),
                        r["text"],
                        r["source"],
                        json.dumps(
                            {loc: neighbors[loc] for loc in r["neighbors"]},
                            ensure_ascii=False,
                        ),
                    ]
                )
    if sum(counts.values()) != manifest["held_rows"]:
        raise ValueError("Incomplete review")
    (out / "priorities.json").write_text(json.dumps(counts, indent=2))
    print(counts)


if __name__ == "__main__":
    triage(Path(sys.argv[1]))
