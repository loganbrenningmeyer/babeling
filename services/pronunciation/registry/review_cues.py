"""Reconstruct rejected cue distances without touching the running renderer."""

import json
import sys
import sqlite3

import process_selection as worker


def raw_timings(r, parts):
    results = []
    for ref, bounds in parts:
        campaign, job, sha = ref
        (text,) = worker.query(f"""select to_json(requested_text) from audio_source
          where edition_sha=decode('{worker.RUN}','hex') and campaign='{campaign}'
          and source_job={int(job)} and master_sha=decode('{sha}','hex')""")
        path = worker.review.stores[campaign] / sha[:2] / sha[2:4] / (sha + ".flac")
        worker.require(worker.digest(path.read_bytes()) == sha, "Master drift")
        x, rate = worker.sf.read(path)
        worker.require(rate == worker.RATE, "Invalid sample rate")
        a, b = bounds
        words = [w for w in r["words"] if a <= w["tokens"][0] < w["tokens"][1] <= b]
        if (
            worker.align.pattern.findall(text) != [w.get("text") for w in words]
            or not words
        ):
            results.append(None)
            continue
        try:
            cache = worker.OUT / "mfa345.db"
            with sqlite3.connect(cache.as_uri() + "?mode=ro", uri=True) as db:
                record = db.execute(
                    "select marks from alignment where id=?",
                    (worker.mfa_provider.Provider.key(sha, r["voice"], text),),
                ).fetchone()
            marks = json.loads(record[0]) if record else None
            if not marks:
                results.append(None)
                continue
            starts, groups = worker.cue_groups(
                [0] + [round(m[0] * rate) for m in marks[1:]], len(x)
            )
            results.append(
                {
                    "starts": starts,
                    "tokens": [
                        [words[i]["tokens"][0], words[j - 1]["tokens"][1]]
                        for i, j in groups
                    ],
                }
            )
        except ValueError:
            results.append(None)
    return results


if __name__ == "__main__":
    worker.review.prepare()
    if "--raw" in sys.argv:
        print(json.dumps(raw_timings(*json.load(sys.stdin))))
        sys.exit(0)
