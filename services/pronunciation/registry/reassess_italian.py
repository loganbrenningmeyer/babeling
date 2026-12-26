"""Reassess exactly the pinned Italian recovery cohort, never the advancing live denominator."""

import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import independent_cuts
import italian_render as ir
import italian_verify
from italian_render import p

BASE = ir.ROOT
ORIGINAL = ir.PATCH
OUT = BASE / "independent_v1"
PATCH = OUT / "patches"


def process(data):
    return ir.process(data, patches=PATCH, align=independent_cuts.aligned_items)


def verified(folder):
    path = folder / "recovered.jsonl"
    report = json.loads((folder / "report.json").read_bytes())
    p.require(
        p.digest(path.read_bytes()) == report["sha256"], "manifest digest mismatch"
    )
    result = {}
    for r in map(json.loads, path.open()):
        name = p.catalog.key(r["batch"], r["page"], r["manifest"], r["par"]) + ".json"
        for change in r["changes"]:
            identity = (name, change["index"])
            p.require(identity not in result, "repeated occurrence")
            result[identity] = change
    return result


def compare(rows):
    baseline = verified(BASE)
    after = verified(OUT)
    gains = Counter()
    stayed = Counter()
    losses = Counter()
    reasons = Counter()
    changes = Counter()
    probe = json.loads((BASE / "phone-check.json").read_bytes())
    blocked = {h for h, record in probe.items() if not record["phones"]}
    for data in rows:
        path = ORIGINAL / key(data)
        row = data[3]
        items = row["words"] + row["sentences"] + [row["paragraph"]]
        old = json.loads(path.read_bytes())
        new = json.loads((PATCH / path.name).read_bytes())
        for a, b in zip(old["changes"], new["changes"], strict=True):
            identity = path.name, a["index"]
            mode = a["mode"]
            p.require(
                (a["previous"], a["index"], mode)
                == (b["previous"], b["index"], b["mode"]),
                "selection mismatch",
            )
            if identity in baseline:
                if identity not in after:
                    losses[mode] += 1
                else:
                    prior = baseline[identity]["clip"]
                    updated = after[identity]["clip"]
                    p.require(
                        all(updated[k] == v for k, v in prior.items()),
                        "existing clip changed",
                    )
                    stayed[mode] += 1
            elif identity in after:
                gains[mode] += 1
                reasons[a["reason"]] += 1
            elif (
                a["reason"] == "shared_group_hold"
                and p.candidate(items[a["index"]])[2] not in blocked
            ):
                changes[b["reason"]] += 1
    p.require(
        sum(stayed.values()) + sum(losses.values()) == len(baseline),
        "missing baseline selections",
    )
    p.require(
        sum(stayed.values()) + sum(gains.values()) == len(after),
        "missing replay selections",
    )
    previous = json.loads((BASE / "report.json").read_bytes())
    p.require(
        sum(changes.values()) + reasons["shared_group_hold"]
        == previous["remaining"]["shared_group_hold"],
        "shared baseline drift",
    )
    report = {
        "retained": stayed,
        "gains": gains,
        "losses": losses,
        "lifted_by_old_reason": reasons,
        "remaining_from_shared": changes,
    }
    (OUT / "comparison.json").write_text(json.dumps(report, indent=2))
    print(report)


def key(data):
    batch, page, manifest, row, _, _ = data
    return p.catalog.key(batch, page, manifest, row["location"][3]) + ".json"


def cohort():
    paths = {f.name for f in ORIGINAL.glob("*.json")}
    rows = [r for r in ir.inputs() if key(r) in paths]
    p.require(
        {key(r) for r in rows} == paths and len(rows) == len(paths), "baseline changed"
    )
    return rows


def main():
    os.umask(0o077)
    PATCH.mkdir(parents=True, exist_ok=True)
    rows = cohort()
    with ProcessPoolExecutor(4, initializer=ir.init, initargs=(OUT,)) as pool:
        print(Counter(pool.map(process, rows, chunksize=8)))
    print(italian_verify.verify(rows, PATCH, OUT))
    compare(rows)


if __name__ == "__main__":
    main()
