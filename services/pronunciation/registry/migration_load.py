"""Atomic shadow import per title. Leaves release and selection heads alone."""

import catalog  # isort: skip

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

from repair_first import RUN, require

from migration_media import HOME, OUT
from selection_store import DB, query


def load(book):
    m = json.loads((OUT / (book + ".manifest.json")).read_bytes())
    batch = m["batch"]
    require(
        batch == catalog.key(*m["spec"]) and m["spec"][1] == book, "manifest mismatch"
    )
    count = sum(m["counts"].values()) - m["counts"]["units"]
    (present,) = query(
        f"select count(*) from audio_playback_plan where batch_sha=decode('{batch}','hex')"
    )
    if present:
        require(present == count, "partial prior import")
        return
    require(shutil.disk_usage(OUT).free > 9 * 1024**3, "insufficient space")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        for ext, sha in zip(["units", "plans"], m["spec"][-3:-1], strict=True):
            sig = hashlib.sha256()
            with (
                gzip.open(OUT / (book + "." + ext + ".gz")) as f,
                open(tmp + "/" + ext, "wb") as out,
            ):
                while buf := f.read(1024**2):
                    sig.update(buf)
                    out.write(buf)
            require(sig.hexdigest() == sha, "input drift")
        sql = f"""begin;
        set local work_mem='128MB';
        set local lock_timeout='8s';
        create temp table units(id text,edition text,build text,book text,lang text,page int,ph text,par int,sid int,kind text,lo int,hi int,th text) on commit drop;
        copy units from '{tmp}/units' with (null '~');
        insert into audio_reader_unit select decode(id,'hex'),edition,build,book,lang,page,decode(ph,'hex'),par,sid,kind,lo,hi,decode(th,'hex') from units on conflict (unit_sha) do nothing;
        create temp table incoming(uid text,voice text,mode text,why text,c text,j bigint,h text,k text,a int,b int,m text,src text,wl int,wh int,tm jsonb,diag jsonb,id bigint default nextval(pg_get_serial_sequence('audio_playback_plan','plan_id'))) on commit drop;
        copy incoming(uid,voice,mode,why,c,j,h,k,a,b,m,src,wl,wh,tm,diag) from '{tmp}/plans' with(null '~');
        analyze incoming;
        do $$begin
        if (select count(*) from incoming)<>{count} or not exists(select from audio_selection_head where batch='{m["spec"][2]}' and revision='{m["spec"][3]}') then raise exception 'snapshot drift';end if;
        if exists(select from incoming i join units u on i.uid=u.id where i.why='ok' and i.mode<>'sequence' and (i.a is null or i.k is null or i.b<=i.a)) then raise exception 'missing evidence';end if;
        end$$;
        insert into audio_playback_plan overriding system value
        select i.id,decode('{batch}','hex'),decode(uid,'hex'),voice,mode,(mode<>'sequence')::int,case when why='ok' then 'verified' else 'pending' end,
        case when u.kind='sentence' then 160 else 0 end,
        jsonb_build_object('manifest','{OUT.relative_to(HOME)}/{book}.manifest.json','reason',why)
        from incoming i join units u on u.id=i.uid;
        insert into audio_playback_part
        select id,0,decode(k,'hex'),decode('{RUN}','hex'),c,j,decode(h,'hex'),a,b,
        case when a is null then 'pending' when mode='extract' then 'verified' else 'unnecessary' end,
        m,'legacy-raw-v1',src,wl,wh,tm,0,coalesce(diag,'{{}}'::jsonb)
        from incoming where k is not null;
        commit;"""
        subprocess.run([DB, "-c", sql], check=True)
        print("COMPLETED", book, flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    for book in sys.argv[1:]:
        load(book)
