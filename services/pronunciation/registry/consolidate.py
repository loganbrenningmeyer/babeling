"""Export only verified campaign data, then atomically import into local PostgreSQL."""

import csv
import getpass
import json
import os
import subprocess
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import catalog
from verify_masters import HOME, SOURCES, read

from sentence_queue import RUN, SCOPE, identity, require, validate  # isort: skip


def export(folder, stage):
    verified = {}
    with (folder / "verified.tsv").open() as f:
        for row in csv.reader(f, delimiter="\t"):
            h, n, frames = row
            verified[h] = (int(n), int(frames))
    handoff = {}
    with (catalog.ROOT / "outputs/audio-registry/handoff/sentences.jsonl").open() as f:
        for item in map(json.loads, f):
            handoff[item["id"]] = item
    with (
        (stage / "receipts.csv").open("w") as out,
        (stage / "spans.csv").open("w") as locations,
    ):
        writer = csv.writer(out)
        for scope in SOURCES:
            with closing(read(folder, scope)) as db:
                meta = dict(
                    db.execute(
                        "select key,value from meta where key in ('signature','scope','image')"
                    )
                )
                require(
                    meta["signature"] == RUN and meta.get("scope", "original") == scope,
                    "Campaign drift",
                )
                sentence = scope == SCOPE
                if not sentence:
                    csv.writer(locations).writerows(
                        db.execute("select book,page,lang,lo,hi,sent,unit from spans")
                    )
                details = {}
                if sentence:
                    for job, key, record, seed, attempt, ref, sha in db.execute(
                        "select s.job,s.candidate,s.record,t.seed,t.attempt,t.reference,t.sha from sentences s join takes t on t.job=s.job"
                    ):
                        validate(json.loads(record))
                        item = handoff.pop(key)
                        require(
                            (job, seed, attempt, ref, sha)
                            == tuple(
                                item[k]
                                for k in (
                                    "job",
                                    "seed",
                                    "attempt",
                                    "reference",
                                    "master",
                                )
                            ),
                            "Sentence handoff mismatch",
                        )
                        details[job] = item
                count = 0
                for (
                    j,
                    u,
                    l,
                    k,
                    v,
                    t,
                    h,
                    n,
                    a,
                    sec,
                ) in db.execute("""select j.id,j.unit,u.lang,u.kind,j.voice,u.text,j.sha,j.bytes,j.attempt,j.seconds
                      from jobs j join units u on u.id=j.unit where j.state='accepted'"""):
                    size, frames = verified[h]
                    require(
                        n == size and abs(frames / 24000 - sec) <= 0.01,
                        "Invalid verification cache",
                    )
                    extra = None
                    if sentence:
                        k = "sentence"
                        item = details.pop(j)
                        require(
                            item["id"] == identity(l, v, t) and item["master"] == h,
                            "Sentence identity",
                        )
                        extra = json.dumps(
                            {
                                x: item[x]
                                for x in (
                                    "id",
                                    "reference",
                                    "seed",
                                    "attempt",
                                    "selection",
                                    "occurrences",
                                )
                            },
                            ensure_ascii=False,
                        )
                        lookup = catalog.key(
                            "frozen-sentence-v1",
                            RUN,
                            l,
                            k,
                            v,
                            t,
                            item["reference"],
                            meta["image"],
                        )
                    else:
                        lookup = catalog.key("frozen-v1", RUN, l, k, v, t)
                    writer.writerow(
                        [
                            "\\x" + lookup,
                            "\\x" + h,
                            "\\x" + RUN,
                            j,
                            v,
                            l,
                            k,
                            n,
                            scope,
                            u,
                            t,
                            frames,
                            a,
                            meta["image"],
                            extra,
                        ]
                    )
                    count += 1
                require(
                    not details
                    and count
                    == db.execute(
                        "select count(*) from jobs where state='accepted'"
                    ).fetchone()[0],
                    "Missing receipts",
                )
                print(scope, count)
    require(not handoff, "Incomplete sentence selection")


def main():
    os.umask(0o077)
    with TemporaryDirectory(dir=HOME) as tmp:
        export(HOME, Path(tmp))
        subprocess.run(
            [
                "psql",
                "-X",
                "-h",
                str(HOME),
                "-p",
                "55439",
                "-U",
                getpass.getuser(),
                "-d",
                "babeling_audio",
                "-v",
                "ON_ERROR_STOP=1",
                "-f",
                str(catalog.HERE / "consolidate.sql"),
            ],
            cwd=tmp,
            env={k: v for k, v in os.environ.items() if not k.startswith("PG")},
            check=True,
        )


if __name__ == "__main__":
    main()
