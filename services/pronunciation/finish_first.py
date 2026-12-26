"""Refresh A.5.4 only where new, and honor the exact A.5.3 cuts reviewed by Logan."""

import json

from acoustic_first import records
from acoustic_report import keyed, report
from consolidate_first import main as consolidate
from realign_first import MODEL, scan
from refresh_first import BASE, OLD, ROOT
from repair_first import default, digest, require

PRIOR = default / "phase-a5-4"
OUT = ROOT / "reconciled"


def approvals():
    approved = {}
    ids = {392881, 546721, 654112, 230071}
    sample = {
        r["job"]: r
        for r in json.loads((OLD / "sample.json").read_text())
        if r["job"] in ids
    }
    for r in records(OLD / "decisions.jsonl"):
        j = r["job"]
        if j not in ids or r["location"] != sample[j]["location"]:
            continue
        require(
            r["master"] == sample[j]["master"] and r["reason"] == "asr_review",
            "Approval mismatch",
        )
        if j == 546721 and r["range"][0] == 0:
            r["postprocess"] = "review_trailing_breath"
        approved[j, tuple(r["location"]), tuple(r["tokens"])] = r
    require(len(approved) == 8, "Review coverage")
    return approved


def finish():
    OUT.mkdir(exist_ok=True)
    if not (BASE / "summary.json").exists():
        report(BASE)
    dest = OUT / "alignment.jsonl"
    if not dest.exists():
        pin = json.loads((PRIOR / "snapshot.json").read_text())
        require(pin["model"] == digest(MODEL.read_bytes()), "Second model drift")
        require(
            digest((PRIOR / "alignment.jsonl").read_bytes())
            == json.loads((PRIOR / "summary.json").read_text())["hashes"][
                "alignment.jsonl"
            ],
            "Cache drift",
        )
        jobs = keyed(BASE / "jobs.jsonl")
        required = {
            r["job"]
            for r in records(BASE / "decisions.jsonl")
            if r["action"] in ("hold", "consider_take")
        }
        with dest.open("w") as f:
            for r in records(PRIOR / "alignment.jsonl"):
                if r["job"] in required and jobs[r["job"]]["master"] == r["master"]:
                    print(json.dumps(r), file=f)
    scan(BASE, OUT)
    consolidate(BASE, OUT, approvals())


if __name__ == "__main__":
    finish()
