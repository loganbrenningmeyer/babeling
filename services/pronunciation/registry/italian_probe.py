"""Check phone support separately for Italian masters with no original JSON."""

import json
import os
from pathlib import Path

from italian_recovery import LIVE, readonly, run


def main():
    os.umask(0o077)
    stores = {}
    for c in ("original", "sentence-v1"):
        db = readonly(LIVE.parent / (c + ".db"))
        stores[c] = Path(
            db.execute("select value from meta where key='store'").fetchone()[0]
        )
    jobs = []
    for r in map(json.loads, (LIVE / "alignment-failures.jsonl").open()):
        if r["voice"].startswith("itIT") and r["reason"] == "missing_output":
            h = r["master"]
            c = next(
                c
                for c, d in stores.items()
                if (d / h[:2] / h[2:4] / (h + ".flac")).exists()
            )
            jobs.append(((c, None, h), r["voice"], r["text"]))
    run(jobs, stores, probe=True)


if __name__ == "__main__":
    main()
