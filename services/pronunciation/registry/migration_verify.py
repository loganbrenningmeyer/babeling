"""Independently check the frozen candidate, then reconcile the PostgreSQL inventory."""

import catalog  # isort: skip

import gzip
import json
import os
import sys
from collections import Counter

from repair_first import require

from migration_media import OUT
from selection_store import query


def inspect(dest):
    index = json.loads((dest / "index.json").read_bytes())
    pending = set(
        map(
            tuple,
            query(
                "select json_build_array(encode(lookup_sha,'hex'),encode(master_sha,'hex')) from audio_take_status where validity!='valid'"
            ),
        )
    )
    receipts = {
        (c, str(j)): (h, k, v, l, t, n)
        for c, j, h, l, v, t, _, _, _, k, n, _ in map(
            json.loads, (OUT / "receipts.jsonl").open()
        )
    }
    counts, units, cuts, ledger, books = Counter(), Counter(), Counter(), {}, {}
    for book, spec in index["books"].items():
        revised = set(map(tuple, spec.get("paragraphs", [])))
        before = counts.copy()
        for folder in [OUT, dest] if revised else [OUT]:
            m = json.loads((folder / (book + ".manifest.json")).read_bytes())
            batch = m["batch"]
            require(
                batch
                == spec["base" if folder == OUT else "revision"]
                == catalog.key(*m["spec"]),
                "batch",
            )
            inventory = {}
            with gzip.open(folder / (book + ".units.gz"), "rt") as f:
                for line in f:
                    uid, _ed, _build, _b, l, page, _ph, par, _sid, kind, a, z, _th = (
                        line.split()
                    )
                    if folder == OUT:
                        units[kind] += 1
                    loc = (int(page), l, int(par))
                    if kind == "paragraph":
                        para = uid
                        members = []
                        boundary = int(a)
                    if kind == "sentence":
                        require(boundary == int(a), "noncontiguous sentence")
                        boundary = int(z)
                        members.append(uid)
                    inventory[uid] = (kind, para, loc, members, int(a), int(z))
            n = parts = ok = 0
            group = None
            ready, sequence = {}, False

            def finish(group, ready, members, sequence):
                if group is None:
                    return
                require(list(ready) == members and members, "sentence coverage")
                if sequence:
                    counts[
                        "paragraph.sequence."
                        + ("ready" if all(ready.values()) else "member_pending")
                    ] += 1

            with gzip.open(folder / (book + ".plans.gz"), "rt") as f:
                for line in f:
                    (
                        uid,
                        v,
                        mode,
                        why,
                        c,
                        j,
                        h,
                        k,
                        a,
                        z,
                        method,
                        src,
                        lo,
                        hi,
                        mapping,
                        _diag,
                    ) = line.rstrip().split("\t")
                    n += 1
                    parts += k != "~"
                    ok += why == "ok"
                    kind, para, loc, children, left, right = inventory[uid]
                    if folder == OUT and loc in revised:
                        continue
                    if (para, v) != group:
                        finish(group, ready, members, sequence)
                        group = (para, v)
                        require(
                            kind == "paragraph"
                            and inventory[children[-1]][-1] == right,
                            "paragraph coverage",
                        )
                        sequence = mode == "sequence"
                        members = children
                        ready = {}
                        prev = {}
                    if mode == "sequence":
                        continue
                    if k != "~":
                        sha, key, voice, language, t, frames = receipts[c, j]
                        require(
                            (sha, key, voice, language, t == "word")
                            == (h, k, v, loc[1], kind == "word"),
                            "receipt",
                        )
                    if why == "ok":
                        require(
                            k != "~" and 0 <= int(a) < int(z) <= frames, "raw range"
                        )
                        if mode == "direct":
                            require((int(a), int(z)) == (0, frames), "whole")
                        else:
                            tm = json.loads(mapping)
                            require(
                                left <= tm[0][0]
                                and tm[-1][1] <= right
                                and tm[0][2] == int(lo)
                                and tm[-1][3] == int(hi),
                                "word ownership",
                            )
                            if h in prev:
                                last, stop = prev[h]
                                require(
                                    stop <= int(a) and (last != left or stop == int(a)),
                                    "adjacency",
                                )
                            prev[h] = (right, int(z))
                            cuts[src + "." + method] += 1
                        why = "receipt_pending" if (k, h) in pending else "ready"
                    counts[kind + "." + mode + "." + why] += 1
                    if kind == "sentence":
                        ready[uid] = why == "ready"
            finish(group, ready, members, sequence)
            require(n == sum(m["counts"].values()) - len(inventory), "plan count")
            ledger[batch] = [n, parts, ok]
        books[book] = counts - before
        print(book, flush=True)
    (dest / "report.json").write_text(
        json.dumps(
            {
                "units": units,
                "plans": counts,
                "cuts": cuts,
                "books": books,
                "ledger": ledger,
            },
            indent=2,
        )
    )


def reconcile(dest):
    report = json.loads((dest / "report.json").read_bytes())
    require(
        dict(
            query(
                "select json_build_array(kind,count(*)) from audio_reader_unit group by kind"
            )
        )
        == report["units"],
        "reader units",
    )
    rows = query("""set work_mem='128MB';set jit=off;set enable_nestloop=off;
        select json_build_array(encode(p.batch_sha,'hex'),json_build_array(count(*),count(x.ordinal),count(*) filter(where p.association='verified')))
        from audio_playback_plan p left join audio_playback_part x using(plan_id) group by p.batch_sha""")
    actual = dict(rows)
    require(
        all(actual.get(k) == v for k, v in report["ledger"].items()), "plan inventory"
    )
    (head,) = query("select json_build_array(batch,revision) from audio_selection_head")
    require(head == json.loads((OUT / "head.json").read_bytes()), "head drift")
    print("Matched all unit, plan, part and association counts. Selection unchanged.")


if __name__ == "__main__":
    os.umask(0o077)
    dest = OUT / sys.argv[1]
    if "--postgres" in sys.argv:
        reconcile(dest)
    else:
        inspect(dest)
