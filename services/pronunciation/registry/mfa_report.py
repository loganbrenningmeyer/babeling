"""Compare shadow decisions and raw post-pause onset distances."""

import csv
import json
from collections import Counter, defaultdict

import numpy as np

from mfa_compare import OUT, group


def timing():
    jobs = json.loads((OUT / "jobs.json").read_bytes())
    aligned = dict(map(json.loads, (OUT / "mfa.jsonl").open()))
    print("jobs", len(jobs), len(aligned))
    errors = Counter()
    for h, (v, t) in jobs.items():
        try:
            group(t, aligned[h])
        except (ValueError, KeyError) as exc:
            errors[v[:2], str(exc) if h in aligned else "no output"] += 1
    print(errors)
    probes = []
    for h, lang, whisper, edges in map(json.loads, (OUT / "probe.jsonl").open()):
        try:
            mfa = group(jobs[h][1], aligned[h])
        except (KeyError, ValueError):
            continue
        for edge in edges:
            if edge < 1 or len(mfa) < 2:
                continue
            # The proxy measures proximity to a pause exit, not reference word identity.
            distances = [
                round(1000 * min(abs(a - edge) for a, _, _ in model[1:]))
                for model in (whisper, mfa)
            ]
            probes.append([h, lang, edge, *distances])
    with (OUT / "onsets.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["master", "language", "pause_end_s", "base_ms", "mfa_ms"])
        w.writerows(probes)
    print("probes", len(probes), len({p[0] for p in probes}))
    for lang in ["all", "de", "it", "fr", "es", "en"]:
        p = np.array([r[-2:] for r in probes if lang == "all" or r[1] == lang])
        if len(p):
            print(
                lang,
                len(p),
                np.median(p, axis=0),
                np.percentile(p, 90, axis=0),
                np.sum(p <= 80, axis=0),
            )


def report():
    metrics = defaultdict(Counter)
    lines = []
    for section in ["other", "de"]:
        for loc, v, states, old, new, results in map(
            json.loads, (OUT / (section + ".jsonl")).open()
        ):
            for i, (s, x, y) in enumerate(zip(states, old, new, strict=True)):
                assert x[:2] == y[:2]
                mode = "sentence" if i < len(states) - 1 else "paragraph"
                lines.append([*loc, v, mode, *x[:2], s, *x[2:], *y[2:]])
                if x[2] == "excluded":
                    continue
                tags = [mode]
                if mode == "sentence":
                    tags.extend([loc[2], s])
                    if s in (
                        "needs_isolation",
                        "listen",
                        "process_cut",
                        "neighbor_review",
                    ):
                        tags.append("shared")
                for tag in tags:
                    metrics[tag][x[2][0] + y[2][0]] += 1
                if y[2] != "verified":
                    metrics["holds"][y[3]] += 1
    assert len(lines) == 3185 + 1534
    with (OUT / "decisions.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "book",
                "page",
                "language",
                "paragraph",
                "narrator",
                "mode",
                "lo",
                "hi",
                "selection",
                "baseline",
                "reason",
                "mfa",
                "mfa_reason",
            ]
        )
        w.writerows(lines)
    for key, c in metrics.items():
        print(key, dict(c))
    print(
        "unchanged words",
        Counter(
            x[2]
            for r, d in json.loads((OUT / "baseline.json").read_bytes())
            for x in d["word"]
        ),
    )


if __name__ == "__main__":
    timing()
    if (OUT / "de.jsonl").exists():
        report()
