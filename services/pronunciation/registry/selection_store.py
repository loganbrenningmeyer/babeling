"""Import the complete private B.3 snapshot, or roll back on any mismatch."""

import csv
import gzip
import json
import subprocess
from collections import Counter

from select_audio import HOME, RUN, catalog, digest, require

DB = catalog.HERE / "local-db"
FILE = HOME / "candidates.jsonl.gz"


def query(sql):
    with subprocess.Popen([DB, "-qAtc", sql], stdout=subprocess.PIPE, text=True) as p:
        for line in p.stdout:
            yield json.loads(line)
        require(p.wait() == 0, "Postgres read failed")


def report():
    sql = """COPY (SELECT book,lang,voice,mode,state,sum(requests) AS requests
    FROM audio_selection_coverage GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5) TO STDOUT CSV HEADER"""
    tmp = HOME / "selection-coverage.tmp"
    with tmp.open("wb") as f:
        subprocess.run([DB, "-qAtc", sql], stdout=f, check=True)
    tmp.replace(HOME / "selection-coverage.csv")


def validate(r, meta, refs):
    pane, build, sha, lo, hi = meta
    require(
        [pane, build, sha] == [r["pane_sha"], r["build"], r["source_sha"]],
        "Pane mismatch",
    )
    counts = Counter()
    for mode, items in [
        ("word", r["words"]),
        ("sentence", r["sentences"]),
        ("paragraph", [r["paragraph"]]),
    ]:
        end = lo
        for item in items:
            a, b = item["tokens"]
            require(
                end <= a < b <= hi and (mode == "word" or a == end),
                "Invalid token coverage",
            )
            end = b
            for key in ("take", "parent"):
                if key in item:
                    require((*item[key], r["voice"]) in refs, "Unknown recording")
            counts[mode + "." + item["state"]] += 1
        require(mode == "word" or end == hi, "Incomplete interval")
    seq = r["paragraph"].get("sequence")
    if seq is not None:
        require(
            seq
            and seq
            == [i for i, s in enumerate(r["sentences"]) if s["state"] != "silent"]
            and all(
                r["sentences"][i]["state"] in ("process", "process_cut") for i in seq
            ),
            "Unsafe sequence",
        )
    return counts


def main():
    subprocess.run(
        [DB, "-qf", catalog.HERE / "../../api/migrations/019_audio_selection.sql"],
        check=True,
    )
    batch = digest(FILE.read_bytes())
    (rev,) = query(
        f"select to_json(revision) from audio_revision_head where encode(edition_sha,'hex')='{RUN}'"
    )
    if list(
        query(
            f"select 1 from audio_selection_head where batch='{batch}' and revision='{rev}'"
        )
    ):
        print("Already active", batch)
        return report()
    refs = set(
        map(
            tuple,
            query(f"""select json_build_array(campaign,s.source_job,encode(s.master_sha,'hex'),voice)
        from audio_source s join audio_take using(lookup_sha,master_sha) where encode(edition_sha,'hex')='{RUN}'"""),
        )
    )
    meta = {
        tuple(row[:4]): row[4:]
        for row in query(f"""select json_build_array(book,page,lang,par,pane_sha,build,source_sha,lo,hi)
        from audio_paragraph where revision='{rev}'""")
    }
    total = Counter()
    with (
        gzip.open(FILE, "rt") as f,
        subprocess.Popen([DB, "-q"], stdin=subprocess.PIPE, text=True) as proc,
    ):
        require(
            json.loads(next(f))
            == {"version": 1, "edition": RUN, "revision": rev, "publish": False},
            "Invalid header",
        )
        with proc.stdin as stream:
            print(
                f"""BEGIN;
            SELECT pg_advisory_xact_lock(831901);
            INSERT INTO audio_selection_batch(batch,revision) VALUES ('{batch}','{rev}') ON CONFLICT DO NOTHING;
            DELETE FROM audio_selection WHERE batch='{batch}';
            COPY audio_selection FROM STDIN CSV;""",
                file=stream,
            )
            writer = csv.writer(stream, lineterminator="\n")
            for line in f:
                r = json.loads(line)
                if "counts" in r:
                    require(total == r["counts"] and not f.read(1), "Totals mismatch")
                    break
                book, page, lang, par = r["location"]
                counts = validate(r, meta[book, page, lang, par], refs)
                total.update(counts)
                writer.writerow(
                    [
                        batch,
                        rev,
                        book,
                        lang,
                        r["voice"],
                        page,
                        par,
                        line.strip(),
                        json.dumps(counts),
                    ]
                )
            else:
                raise ValueError("Missing footer")
            require(digest(FILE.read_bytes()) == batch, "Changed during import")
            print(r"\.", file=stream)
            print(
                f"""LOCK TABLE audio_revision_head IN SHARE MODE;
            DO $$ BEGIN
            IF NOT EXISTS(SELECT FROM audio_revision_head WHERE revision='{rev}') OR EXISTS(
              SELECT book,lang,voice,page,par FROM audio_paragraph
              JOIN (SELECT DISTINCT lang,voice FROM audio_take JOIN audio_source USING(lookup_sha,master_sha)
                    WHERE encode(edition_sha,'hex')='{RUN}') v USING(lang) WHERE revision='{rev}'
              EXCEPT SELECT book,lang,voice,page,par FROM audio_selection WHERE batch='{batch}')
            THEN RAISE EXCEPTION 'Incomplete or stale selection'; END IF; END $$;
            INSERT INTO audio_selection_head VALUES ('{rev}','{batch}')
            ON CONFLICT(revision) DO UPDATE SET batch=excluded.batch;
            COMMIT;""",
                file=stream,
            )
        require(proc.wait() == 0, "Import failed")
    print("Activated", batch)
    report()


if __name__ == "__main__":
    main()
