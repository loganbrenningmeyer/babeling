"""File V2 recordings into the shared playback tables of migration 021.

    python -m pipeline_v2.import_takes QUEUE PANES FOLDER... --database NAME

QUEUE is the bound 4I folder, PANES its reader export and each FOLDER a cloud
folder. One transaction. A repeated run with the same takes adds nothing.
Sentence takes count only after the skipped-words check. Punctuation-only
sentences get a 'silent' plan, which needs migration 022.
"""

import argparse
import csv
import json
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from itertools import groupby
from pathlib import Path

from prepare import here

from .reuse import key
from .reuse_keys import key as digest

GAP_MS = 160
COLUMNS = {
    "unit": "sha edition build book lang page pane par sid kind lo hi text",
    "request": "lookup lang voice kind requested profile",
    "take": "lookup master run job voice lang kind bytes",
    "source": "edition campaign job lookup master requested frames attempt image",
    "plan": "unit voice mode parts association gap",
    "part": "unit voice ordinal lookup edition campaign job master frames pause",
}


def read_takes(folder):
    """Takes that may play. Sentences need a passing word check."""
    with closing(sqlite3.connect((folder / "queue.db").as_uri() + "?mode=ro", uri=True)) as db:
        meta = dict(db.execute("select * from meta"))
        rows = db.execute(
            """select s.lookup,j.id,j.sha,j.bytes,t.frames,t.attempt,t.prompt,j.voice,j.kind
            from jobs j join source s on s.job=j.id join takes t on t.job=j.id and t.sha=j.sha
            where j.state='accepted' and (j.kind='word' or exists(select 1 from checks c
             where c.job=j.id and c.sha=j.sha and c.verdict='passed'))"""
        ).fetchall()
    return meta, {r[0]: r for r in rows}


def paragraphs(page):
    """Paragraph units and their sentence IDs, hashed as the contract defines."""
    words, spaces, sids, pars = (page[k] for k in ("words", "spaces", "sentIds", "parIds"))
    pane = digest(words, spaces, sids, pars)
    for par, found in groupby(range(len(words)), pars.__getitem__):
        span = list(found)
        lo, hi = span[0], span[-1] + 1
        text = digest(words[lo:hi], spaces[lo:hi])
        unit = digest(
            "reader-unit-v1", page["edition"], page["build"], page["book"], page["lang"],
            page["page"], pane, par, None, "paragraph", lo, hi, text,
        )
        row = [unit, page["edition"], page["build"], page["book"], page["lang"], page["page"],
               pane, par, None, "paragraph", lo, hi, text]
        yield row, list(dict.fromkeys(sids[i] for i in span))


def collect(queue, panes, folders):
    rows = {name: {} for name in COLUMNS}
    q = sqlite3.connect((queue / "queue.db").as_uri() + "?mode=ro", uri=True)
    for folder in folders:
        meta, takes = read_takes(folder)
        lang = meta["lang"]
        if meta["queue"] != queue.name:
            raise ValueError("Folder belongs to another queue")
        voices = json.loads(meta["profiles"])
        campaign = f"{meta['engine']}-{lang}"
        images = meta.get("image")

        def unit(binding, location, sid_kind):
            book, page, par, sid = location.split(":")
            rows["unit"][binding["unit_sha"]] = [
                binding["unit_sha"], binding["edition"], binding["build"], book, lang, int(page),
                binding["pane_sha"], int(par), int(sid), sid_kind, binding["lo"], binding["hi"],
                binding["text_sha"],
            ]
            return binding["unit_sha"]

        def part(unit_sha, voice, ordinal, request, pause):
            lookup, prompt, kind, target, alternate = request
            rows["request"][lookup] = [
                lookup, lang, voice, kind, prompt,
                json.dumps({"voice": voices[voice], "target": target, "alternate": alternate,
                            "key_version": "v2"}, ensure_ascii=False),
            ]
            take = takes.get(lookup)
            if not take:
                rows["part"][unit_sha, voice, ordinal] = [
                    unit_sha, voice, ordinal, lookup, None, None, None, None, None, pause]
                return False
            _, job, sha, size, frames, attempt, used, _, _ = take
            rows["take"][lookup, sha] = [lookup, sha, queue.name, job, voice, lang, kind, size]
            rows["source"][job, sha] = [
                queue.name, campaign, job, lookup, sha, used, frames, attempt, images or voices[voice][1]]
            rows["part"][unit_sha, voice, ordinal] = [
                unit_sha, voice, ordinal, lookup, queue.name, campaign, job, sha, frames, pause]
            return True

        def plan(unit_sha, voice, mode, parts, ready, gap):
            rows["plan"][unit_sha, voice] = [
                unit_sha, voice, mode, parts, "verified" if ready else "pending", gap]

        sentence_units = {}
        for location, binding in q.execute(
            "select location,binding from sentence where lang=? and binding is not null", (lang,)
        ):
            sentence_units[location] = unit(json.loads(binding), location, "sentence")
        members = {}
        for location, ordinal, pause, voice, *request in q.execute(
            """select m.location,m.ordinal,m.pause_ms,r.voice,r.lookup,r.prompt,r.kind,r.target,r.alternate
            from member m join request r on r.id=m.request where m.lang=? order by m.location,r.voice,m.ordinal""",
            (lang,),
        ):
            if location in sentence_units:
                members.setdefault((location, voice), []).append((ordinal, pause, request))
        ready = set()
        for (location, voice), parts in members.items():
            unit_sha = sentence_units[location]
            found = [
                part(unit_sha, voice, n, request, pause if n < len(parts) - 1 else 0)
                for n, pause, request in parts
            ]
            mode = "direct" if len(parts) == 1 else "pieces"
            plan(unit_sha, voice, mode, len(parts), all(found), GAP_MS)
            if all(found):
                ready.add((location, voice))
        for location, binding, voice, *request in q.execute(
            """select w.location,w.binding,r.voice,r.lookup,r.prompt,r.kind,r.target,r.alternate
            from word w join occurrence o on o.location=w.location and o.lo=w.lo and o.hi=w.hi
            join request r on r.id=o.request and r.kind='word' and r.lang=w.lang
            where w.lang=? and w.binding is not null""",
            (lang,),
        ):
            unit_sha = unit(json.loads(binding), location, "word")
            plan(unit_sha, voice, "direct", 1, part(unit_sha, voice, 0, request, 0), 0)
        # Punctuation-only sentences have nothing to record. Say so explicitly, or
        # the sequence views would keep waiting for their audio.
        silent = set()
        for (location,) in q.execute(
            "select location from sentence where lang=? and mode='silent' and binding is not null", (lang,)
        ):
            for voice in voices:
                plan(sentence_units[location], voice, "silent", 0, True, 0)
                silent.add((location, voice))
        with panes.open() as stream:
            for page in map(json.loads, stream):
                if page["lang"] != lang:
                    continue
                for row, sids in paragraphs(page):
                    rows["unit"][row[0]] = row
                    locations = [f"{page['book']}:{page['page']}:{row[7]}:{s}" for s in sids]
                    for voice in voices:
                        # A missing or held sentence leaves the paragraph pending.
                        here_ = [(x, voice) for x in locations]
                        plan(row[0], voice, "sequence", 0,
                             all(x in ready or x in silent for x in here_) and any(x in ready for x in here_), 0)
    q.close()
    return rows


SQL = """
begin;
create temp table u(sha text,edition text,build text,book text,lang text,page int,pane text,par int,sid int,kind text,lo int,hi int,text text) on commit drop;
create temp table r(lookup text,lang text,voice text,kind text,requested text,profile jsonb) on commit drop;
create temp table t(lookup text,master text,run text,job bigint,voice text,lang text,kind text,bytes bigint) on commit drop;
create temp table s(edition text,campaign text,job bigint,lookup text,master text,requested text,frames bigint,attempt int,image text) on commit drop;
create temp table p(unit text,voice text,mode text,parts int,association text,gap int) on commit drop;
create temp table x(unit text,voice text,ordinal int,lookup text,edition text,campaign text,job bigint,master text,frames bigint,pause int) on commit drop;
{copies}
insert into audio_reader_unit select decode(sha,'hex'),edition,build,book,lang,page,decode(pane,'hex'),par,sid,kind,lo,hi,decode(text,'hex') from u on conflict (unit_sha) do nothing;
insert into audio_request select decode(lookup,'hex'),lang,voice,kind,requested,profile from r on conflict do nothing;
insert into audio_take select decode(lookup,'hex'),decode(master,'hex'),decode(run,'hex'),job,voice,lang,kind,bytes from t on conflict do nothing;
insert into audio_take_status select decode(lookup,'hex'),decode(master,'hex'),'valid','v2-acoustic+words-1','{{}}' from t on conflict do nothing;
insert into audio_source(edition_sha,campaign,source_job,source_unit,lookup_sha,master_sha,requested_text,frames,sample_rate,attempt,image)
 select decode(edition,'hex'),campaign,job,job,decode(lookup,'hex'),decode(master,'hex'),requested,frames,24000,attempt,image from s on conflict do nothing;
do $$begin
 if not exists(select from audio_playback_plan where batch_sha=decode('{batch}','hex')) then
  insert into audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,gap_after_ms,provenance)
   select decode('{batch}','hex'),decode(unit,'hex'),voice,mode,parts,association,gap,'{provenance}'::jsonb from p;
  analyze audio_playback_plan;
  analyze x;
  insert into audio_playback_part(plan_id,ordinal,lookup_sha,edition_sha,campaign,source_job,master_sha,start_sample,end_sample,extraction,boundary_method,alignment_source,pause_ms)
   select a.plan_id,x.ordinal,decode(x.lookup,'hex'),decode(x.edition,'hex'),x.campaign,x.job,decode(x.master,'hex'),
    case when x.master is not null then 0 end,x.frames,case when x.master is null then 'pending' else 'unnecessary' end,
    case when x.master is not null then 'whole' end,case when x.master is not null then 'none' end,x.pause
   from x join audio_playback_plan a on a.batch_sha=decode('{batch}','hex') and a.unit_sha=decode(x.unit,'hex') and a.voice=x.voice;
 end if;
end$$;
commit;
"""


def load(rows, queue, database):
    batch = key("v2-import-1", queue.name, sorted(map(list, rows["take"])),
                sorted([list(k) + v[4:5] for k, v in rows["plan"].items()]))
    with tempfile.TemporaryDirectory() as tmp:
        copies = []
        for name, alias in zip(COLUMNS, "urtspx", strict=True):
            path = Path(tmp) / name
            with path.open("w", newline="") as f:
                writer = csv.writer(f)
                for row in rows[name].values():
                    writer.writerow(["\\N" if v is None else v for v in row])
            copies.append(f"\\copy {alias} from '{path}' with (format csv, null '\\N')")
        script = Path(tmp) / "import.sql"
        script.write_text(SQL.format(
            copies="\n".join(copies), batch=batch,
            provenance=json.dumps({"queue": queue.name, "importer": "v2-import-1"}),
        ))
        subprocess.run([here / "registry/local-db", "-q", "-d", database, "-f", script], check=True)
    return batch


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("queue", type=Path)
    parser.add_argument("panes", type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--database", required=True)
    args = parser.parse_args()
    queue = args.queue.resolve()
    summary = json.loads((queue / "summary.json").read_text())
    import hashlib

    if hashlib.sha256(args.panes.read_bytes()).hexdigest() != summary["panes"]:
        raise ValueError("Panes differ from the ones the queue was bound to")
    rows = collect(queue, args.panes, args.folders)
    batch = load(rows, queue, args.database)
    print("batch", batch, {k: len(v) for k, v in rows.items()})


if __name__ == "__main__":
    main()
