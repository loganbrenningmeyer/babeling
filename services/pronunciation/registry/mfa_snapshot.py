"""Freeze the first B4 snapshot for read-only paired alignment experiments."""

import json
import shutil
from collections import Counter

import selection_review as review
from quality import ROOT, digest, query, require
from select_audio import RUN, WORD

ROOT = ROOT.parent / "processed"
OUT = ROOT / "mfa345"


def prepare():
    review.prepare()
    corpus = OUT / "input"
    corpus.mkdir(parents=True, exist_ok=True)
    data = list(
        query("""select json_build_array(mapping,decisions) from audio_quality join audio_current_selection
    using(batch,book,lang,voice,page,par) where policy='v1' and checked_at<'2026-12-22 04:01:48-05'
    order by book,lang,voice,page,par""")
    )
    counts = Counter(
        (mode, c, reason)
        for r, d in data
        for mode, items in d.items()
        for _, _, c, reason in items
    )
    require(
        counts
        == Counter(
            {
                (m, c, r): n
                for m, c, r, n in json.loads((ROOT / "quality-first.json").read_text())[
                    "rows"
                ]
            }
        ),
        "snapshot drift",
    )
    (OUT / "baseline.json").write_text(json.dumps(data))
    refs = {
        tuple(x.get("parent") or x.get("take")): r["voice"]
        for r, d in data
        for x in [*r["sentences"], r["paragraph"]]
        if x.get("parent") or x.get("take")
    }
    jobs = {}
    for (
        c,
        j,
        h,
        t,
    ) in query(f"""select json_build_array(campaign,s.source_job,encode(s.master_sha,'hex'),requested_text)
    from audio_source s join audio_take using(lookup_sha,master_sha) where kind!='word' and encode(edition_sha,'hex')='{RUN}'"""):
        if (c, j, h) not in refs:
            continue
        v = refs[c, j, h]
        folder = corpus / v[:4] / v
        folder.mkdir(parents=True, exist_ok=True)
        path = review.stores[c] / h[:2] / h[2:4] / (h + ".flac")
        require(digest(path.read_bytes()) == h, "master drift")
        shutil.copyfile(path, folder / (h + ".flac"))
        (folder / (h + ".lab")).write_text(" ".join(WORD.findall(t)).lower())
        jobs[h] = [v, t]
    require(len(jobs) == len(refs), "missing or repeated master")
    (OUT / "jobs.json").write_text(json.dumps(jobs))
    print(Counter(v[:4] for v, t in jobs.values()))


if __name__ == "__main__":
    prepare()
