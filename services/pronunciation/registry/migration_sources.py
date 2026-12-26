"""Bind verified bytes to existing receipt identities. Never overwrite validity."""

import catalog  # isort: skip

import json
import subprocess

import prepare
import spoken
from repair_first import RUN, require

from migration_media import OUT, db
from selection_store import DB


def main():
    require(not any(OUT.glob("*.manifest.json")), "base already frozen")
    refs = json.loads((prepare.pilot / "optimize/abc/private/input").read_bytes())[
        "refs"
    ]
    media = {
        (c, j): (h, n, err)
        for c, j, h, n, _, err in map(json.loads, (OUT / "media.jsonl").open())
    }
    profiles = {v: catalog.key(r) for v, r in refs.items()}
    byjob = {}
    for c in ["original", "sentence-v1"]:
        for j, v, kind, lang, t, h, b, attempt in db(c + ".db").execute(
            "select j.id,j.voice,j.kind,u.lang,u.text,j.sha,j.bytes,j.attempt from jobs j join units u on j.unit=u.id where j.state='accepted'"
        ):
            byjob[c, j] = (
                v,
                kind if c == "original" else "sentence",
                lang,
                t,
                h,
                b,
                attempt,
            )
    with (OUT / "checks.tsv").open("w") as out:
        for c, j, h, l, v, k, t, u, a, key, n, b in map(
            json.loads, (OUT / "receipts.jsonl").open()
        ):
            vv, kk, ll, tt, hh, bb, aa = byjob.pop((c, j))
            require((vv, kk, ll, hh, bb, aa) == (v, k, l, h, b, a), "job receipt drift")
            if tt != t:
                print("unmatched", c, j, flush=True)
            sha, frames, error = media.pop((c, j))
            require(sha == h and frames == n and not error, "invalid master")
            ref = (
                v + "w"
                if (
                    k == "word" and v + "w" in refs or k != "word" and v == "esESm12-v1"
                )
                else v
            )
            try:
                prompt = t if c != "original" else spoken.prompt(l, k, t, v, a)
                if k == "word" and ref != v and not prompt.endswith((".", "!")):
                    prompt += "."
            except (IndexError, KeyError):
                prompt = None
            print(
                c,
                j,
                h,
                key,
                n,
                b,
                ref,
                profiles[ref],
                catalog.key(prompt) if prompt else "-",
                "pending" if a >= 2 or not prompt or tt != t else "valid",
                sep="\t",
                file=out,
            )
    require(not byjob and not media, "incomplete inventory")
    sql = f"""BEGIN;
    create temp table checks(c text,j bigint,h text,k text,n int,b int,ref text,r text,pr text,status text) on commit drop;
    copy checks from '{OUT}/checks.tsv';
    set local work_mem='128MB';
    create temp table checked on commit drop as select s.*,t.lang,t.voice,t.kind,ref,r,pr,status from checks join audio_source s on campaign=c and source_job=j and master_sha=decode(h,'hex') and lookup_sha=decode(k,'hex') and frames=n join audio_take t using(lookup_sha,master_sha) where edition_sha=decode('{RUN}','hex') and sample_rate=24000 and t.byte_count=b;
    do $$begin if (select count(*) from checked)<>(select count(*) from checks) then raise exception 'missing source';end if;end$$;
    insert into audio_request select lookup_sha,lang,voice,kind,requested_text,jsonb_build_object('campaign',campaign,'image',image,'attempt',attempt,'reference',coalesce(sentence_provenance->>'reference',ref),'reference_sha',r,'policy','legacy-receipt-v1','reconstructed_prompt_sha',nullif(pr,'-')) from checked on conflict do nothing;
    insert into audio_take_status select lookup_sha,master_sha,status,'legacy-flac-v1',jsonb_build_object('frames',frames,'attempt',attempt) from checked on conflict do nothing;
    commit;"""
    subprocess.run([DB, "-c", sql], check=True)


if __name__ == "__main__":
    main()
