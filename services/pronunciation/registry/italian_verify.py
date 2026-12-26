"""Re-audit the combined private pages. Only emit replacements for verified failures."""

import json
import os
from collections import Counter

from italian_render import LIVE, PATCH, ROOT, classify, inputs, p, readonly


def verify(rows, patches=PATCH, destination=ROOT):
    os.umask(0o077)
    probe = json.loads((ROOT / "phone-check.json").read_bytes())
    blocked = {h for h, record in probe.items() if not record["phones"]}
    unaligned = {
        r["master"] for r in map(json.loads, (ROOT / "alignment-failures.jsonl").open())
    }
    stats = Counter()
    reasons = Counter()
    masters = set()
    output = destination / "recovered.jsonl"
    tmp = output.with_suffix(".tmp")
    missing = 0
    with tmp.open("w") as out:
        for batch, page, manifest, row, old, position in rows:
            par = row["location"][3]
            path = patches / (p.catalog.key(batch, page, manifest, par) + ".json")
            if not path.exists():
                missing += 1
                continue
            patch = json.loads(path.read_bytes())
            p.require(
                [patch[k] for k in ("batch", "page", "manifest", "par", "position")]
                == [batch, page, manifest, par, position],
                "patch drift",
            )
            raw = (LIVE / batch / (p.catalog.key(*page) + ".json")).read_bytes()
            p.require(p.digest(raw) == manifest, "stale page")
            result = json.loads(raw)["rows"][position]
            expected = json.loads(json.dumps(old))
            items = row["words"] + row["sentences"] + [row["paragraph"]]
            changes = []
            for change in patch["changes"]:
                i = change["index"]
                mode = change["mode"]
                stats[mode + "_failed_before"] += 1
                p.require(result[i] == {"hold": change["previous"][3]}, "not a failure")
                ref = p.candidate(items[i])
                clip = change["clip"]
                if change["previous"][3] == "mfa_missing_output":
                    p.require(ref[2] in probe, "phone check missing")
                if ref[2] in unaligned:
                    reasons["missing_alignment"] += 1
                    continue
                if not clip or ref[2] in blocked:
                    reasons[
                        "no_speech_phones" if ref[2] in blocked else change["reason"]
                    ] += 1
                    continue
                p.require(
                    clip["master"] == ref[2] and change["decision"][2] == "verified",
                    "invalid recovery",
                )
                result[i] = {"clips": [clip]}
                j = i - len(row["words"]) if mode == "sentence" else 0
                expected[mode][j] = change["decision"]
                masters.add(ref[2])
                changes.append(change)
                stats[mode + "_recovered"] += 1
            if changes:
                check(row, result, expected, changes, destination)
                print(json.dumps(dict(patch, changes=changes)), file=out)
    p.require(not missing, f"{missing} paragraphs still pending")
    tmp.replace(output)
    db = readonly(ROOT / "mfa345.db")
    mapped = db.execute(
        "select count(*) from alignment where marks!='null'"
    ).fetchone()[0]
    total = db.execute("select count(*) from alignment").fetchone()[0]
    comparison = {
        h: ok for h, ok, _ in map(json.loads, (ROOT / "comparison.jsonl").open())
    }
    stats.update(
        aligned=mapped,
        recordings=total,
        json_matches=sum(comparison.values()),
        recovered_masters=len(masters),
    )
    report = {
        "counts": stats,
        "remaining": reasons,
        "sha256": p.digest(output.read_bytes()),
    }
    (destination / "report.json").write_text(json.dumps(report, indent=2))
    return report


def main():
    print(verify(inputs()))


def check(row, result, expected, changes, destination):
    fresh = {entry["clip"]["sha"] for entry in changes}
    p.require(
        classify(row, result, fresh, destination) == expected,
        "combined decision mismatch",
    )


if __name__ == "__main__":
    main()
