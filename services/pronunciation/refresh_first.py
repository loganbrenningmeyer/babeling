"""A.5.5 refresh, reusing verified A.5.3 timelines only for identical inputs."""

import json
import shutil

from acoustic_first import default, digest, freeze, records, require, scan
from acoustic_report import keyed

ROOT = default / "phase-a5-5"
BASE = ROOT / "base"
OLD = default / "phase-a5-3"


def refresh():
    ROOT.mkdir(exist_ok=True)
    if not BASE.exists():
        freeze(BASE)
        snap = json.loads((OLD / "summary.json").read_text())
        for name, h in snap["hashes"].items():
            require(digest((OLD / name).read_bytes()) == h, "A.5.3 drift")
        for k in ("model", "source"):
            require(
                json.loads((BASE / "snapshot.json").read_text())[k]
                == snap["snapshot"][k],
                "Recipe drift",
            )
        old = keyed(OLD / "jobs.jsonl")
        same = {
            r["job"]
            for r in records(BASE / "jobs.jsonl")
            if r["state"] == "accepted" and old[r["job"]] == r
        }
        for name in ("marks.jsonl", "processed.jsonl"):
            with (BASE / name).open("w") as out:
                for line in (OLD / name).open():
                    if json.loads(line)["job"] in same:
                        out.write(line)
        shutil.copyfile(OLD / "sample.json", BASE / "sample.json")
    scan(BASE, 5)


if __name__ == "__main__":
    refresh()
