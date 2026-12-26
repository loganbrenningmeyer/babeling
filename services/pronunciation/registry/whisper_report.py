"""Verify the staged fallback manifest and join the listener labels by occurrence."""

import json
from collections import Counter, defaultdict

from whisper_hold_trial import BASE, OUT, a, inputs, p, review


def identity(r):
    return (*r["page"], r["par"], *r["tokens"], r["mode"], r["sha"], r["reason"])


def main():
    baseline = json.loads((BASE / "report.json").read_bytes())
    rows = list(map(json.loads, (OUT / "trial.jsonl").open()))
    seen = {tuple(r["id"]): r for r in rows}
    need = p.require
    need(
        len(seen) == len(rows)
        and Counter(r["reason"] for r in rows) == baseline["remaining"],
        "population mismatch",
    )
    old = a.verified(BASE)
    need(set(seen).isdisjoint(old), "overwriting a verified selection")
    for data, held, _ in inputs():
        row = data[3]
        items = row["words"] + row["sentences"] + [row["paragraph"]]
        for i, why in held.items():
            r = seen[a.key(data), i]
            need(
                r["reason"] == why
                and r["sha"] == p.candidate(items[i])[2]
                and r["tokens"] == items[i]["tokens"],
                "wrong selection",
            )
            if "clip" in r:
                c = r["clip"]
                h = c["sha"]
                need(
                    c["master"] == r["sha"]
                    and p.digest((OUT / "media" / h[:2] / (h + ".m4a")).read_bytes())
                    == h,
                    "media drift",
                )
                need(c["coarse"] == (r["stage"] == 2), "unexpected cue policy")
                need(
                    all(
                        r["tokens"][0] <= u < v <= r["tokens"][1]
                        for u, v in c["tokens"]
                    ),
                    "cue range",
                )
    notes = json.loads(review.read_bytes())
    need(
        notes["samples_sha256"]
        == p.digest((review.parent / "samples.json").read_bytes()),
        "review drift",
    )
    labels = {identity(x) for x in notes["reviews"]}
    reviewed = [r for r in rows if identity(r) in labels]
    need(len(reviewed) == len(labels), "review mismatch")
    by = defaultdict(Counter)
    for r in rows:
        for key in ("all", r["mode"], r["reason"]):
            by[key][str(r.get("stage", "held"))] += 1
    report = {
        "counts": by,
        "stages_by_method": Counter(
            str(r["stage"]) + " " + r["clip"]["timeline"] for r in rows if "clip" in r
        ),
        "previously_reviewed": [
            {"reason": r["reason"], "stage": r.get("stage"), "id": r["id"]}
            for r in reviewed
        ],
        "reviewed": Counter(str(r.get("stage", "held")) for r in reviewed),
        "retained": len(old),
        "first_hold": Counter(
            r["attempts"].get("1-whisper-base") for r in rows if r.get("stage") != 1
        ),
        "sha256": p.digest((OUT / "trial.jsonl").read_bytes()),
    }
    (OUT / "summary.json").write_text(json.dumps(report, indent=2))
    print({k: v for k, v in report.items() if k != "previously_reviewed"})


if __name__ == "__main__":
    main()
