"""Cross-check the candidate with PostgreSQL's playback views, sharing part checks."""

import json
import os
import subprocess
import sys
import tempfile
from collections import Counter

import catalog  # noqa: F401  # isort: skip
from repair_first import require

from migration_media import OUT
from selection_store import DB


def check(dest):
    index = json.loads((dest / "index.json").read_bytes())
    report = json.loads((dest / "report.json").read_bytes())
    expected = Counter()
    for tag, count in report["plans"].items():
        kind, mode, why = tag.split(".")
        expected[kind, mode, why == "ready"] += count
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        with (
            open(tmp + "/overrides", "w") as rows,
            open(tmp + "/batches", "w") as titles,
        ):
            for book, spec in index["books"].items():
                print(book, spec["base"], sep="\t", file=titles)
                for page, lang, par in spec.get("paragraphs", []):
                    print(book, page, lang, par, spec["revision"], sep="\t", file=rows)
        # Evaluate the installed readiness SQL with the identical part view
        # materialized once for reuse by direct plans and sequence members.
        sql = f"""
        begin;
        set local jit=off;
        set local work_mem='128MB';
        set local max_parallel_workers_per_gather=0;
        set local enable_nestloop=off;
        set local enable_mergejoin=off;
        create temp table base(book text primary key,h text) on commit drop;
        create temp table overrides(book text,page int,lang text,par int,h text,primary key(book,page,lang,par)) on commit drop;
        copy base from '{tmp}/batches';
        copy overrides from '{tmp}/overrides';
        analyze base;
        analyze overrides;
        create temp table checked on commit drop as select * from audio_plan_readiness;
        analyze checked;
        do $$begin
            execute 'create temp view members as '||replace(pg_get_viewdef('audio_sequence_members'::regclass,true),'audio_plan_readiness','checked');
            execute 'create temp view eligibility as '||replace(replace(pg_get_viewdef('audio_playback_readiness'::regclass,true),'audio_plan_readiness','checked'),'audio_sequence_members','members');
        end$$;
        select json_build_array(u.kind,e.mode,e.audio_ready,count(*))
        from eligibility e join audio_reader_unit u using(unit_sha)
        join base b on b.book=u.book left join overrides o
        on (o.book,o.page,o.lang,o.par)=(u.book,u.page,u.lang,u.par)
        where e.batch_sha=decode(coalesce(o.h,b.h),'hex') group by u.kind,e.mode,e.audio_ready;
        rollback;
        """
        data = subprocess.check_output([DB, "-qAtc", sql], text=True)
        actual = {(k, m, ok): n for k, m, ok, n in map(json.loads, data.splitlines())}
        print(actual, flush=True)
        require(actual == expected, "playback view differs from inventory")
        (dest / "eligibility.json").write_text(
            json.dumps(sorted([*k, n] for k, n in actual.items()), indent=2)
        )


if __name__ == "__main__":
    os.umask(0o077)
    check(OUT / sys.argv[1])
