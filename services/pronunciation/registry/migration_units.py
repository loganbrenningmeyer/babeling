"""Freeze per-pane reader identity separately from each voice's choices."""

import catalog  # isort: skip

import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby

from api.services.catalog_spelling import pane_digest, project
from prepare import default, digest, verified
from repair_first import PINS, require

from migration_media import OUT


def groups(seq, lo, hi):
    for sid, idx in groupby(range(lo, hi), key=seq.__getitem__):
        indices = list(idx)
        yield sid, indices[0], indices[-1] + 1


def pane(r, n, lang, pairs):
    k = next(k for k, v in pairs.items() if lang in k.split("-") and v)
    side = "src" if k.startswith(lang) else "tgt"
    p = pairs[k][side]
    if lang == r["lang"] and str(n) in r["edits"]:
        check, edits = r["edits"][str(n)]
        require(check == pane_digest(p), "edit drift")
        p = project(pairs[k], side, edits)[side]
    return p


def export(book):
    published = (default / "published.json").read_bytes()
    require(digest(published) == PINS["published.json"], "release drift")
    r = json.loads(published)[book]
    pin = r["pin"]
    pages = json.loads(verified(pin))["pages"]
    seen = set()
    total = 0
    with (
        gzip.open(OUT / (book + ".rows.gz")) as f,
        gzip.open(OUT / (book + ".pane.tmp"), "wt", compresslevel=1) as out,
    ):
        for n, rows in groupby(map(json.loads, f), lambda row: row["location"][1]):
            require(n not in seen and n not in r["view"]["skip"], "unexpected page")
            seen.add(n)
            pairs = json.loads(gzip.decompress(verified(pages[str(n)])))["alignments"]
            langs = set()
            for lang, data in groupby(rows, lambda row: row["location"][2]):
                require(lang not in langs, "duplicate pane")
                langs.add(lang)
                p = pane(r, n, lang, pairs)
                w, sp, sids, pars = [
                    p[k] for k in ("words", "spaces", "sentIds", "parIds")
                ]
                ph = catalog.key(w, sp, sids, pars)
                require(
                    ph == pane_digest(p)
                    and len(w) == len(sp) == len(sids) == len(pars),
                    "pane drift",
                )
                selections = {}
                for row in data:
                    b, _, _, i = row["location"]
                    require(
                        b == book
                        and row["pane_sha"] == ph
                        and row["build"] == pin["build"],
                        f"pin drift {book} {n} {lang}",
                    )
                    selections.setdefault(i, []).append(row)
                hidden = r["view"]["hide"].get(str(n), [0, []])[1]
                for i, (par, lo, hi) in enumerate(groups(pars, 0, len(w))):
                    rows = selections.pop(i, [])
                    require(
                        bool(rows) == (i not in hidden),
                        f"visibility {book} {n} {lang} {i}",
                    )
                    chunks = [a + b for a, b in zip(w, sp)]
                    for row in rows:
                        require(
                            row["paragraph"]["tokens"] == [lo, hi]
                            and digest("".join(chunks[lo:hi]).encode())
                            == row["source_sha"],
                            "paragraph drift",
                        )
                    sentences = list(groups(sids, lo, hi))
                    require(
                        len({x[0] for x in sentences}) == len(sentences),
                        "disjoint sentence id",
                    )
                    words = sorted(
                        {tuple(q["tokens"]) for row in rows for q in row["words"]}
                    )
                    units = []

                    def add(
                        sid,
                        kind,
                        a,
                        b,
                        w=w,
                        sp=sp,
                        lang=lang,
                        n=n,
                        ph=ph,
                        par=par,
                        units=units,
                    ):
                        th = catalog.key(w[a:b], sp[a:b])
                        uid = catalog.key(
                            "reader-unit-v1",
                            (pin["release"] or pin["sha256"]),
                            pin["build"],
                            book,
                            lang,
                            n,
                            ph,
                            par,
                            sid,
                            kind,
                            a,
                            b,
                            th,
                        )
                        units.append([uid, sid, kind, a, b, th])

                    add(None, "paragraph", lo, hi)
                    for sid, a, b in sentences:
                        add(sid, "sentence", a, b)
                    for a, b in words:
                        require(lo <= a < b <= hi, "word outside paragraph")
                        if sids[a] == sids[b - 1]:
                            add(sids[a], "word", a, b)
                        else:
                            print(
                                "crossing word reported",
                                book,
                                n,
                                lang,
                                a,
                                b,
                                flush=True,
                            )
                    total += len(units)
                    print(
                        json.dumps(
                            [book, n, lang, i, par, ph, units, chunks[lo:hi], rows],
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ),
                        file=out,
                    )
                require(not selections, "extra rows")
            require(langs == {"en", "de", "es", "it", "fr"}, "incomplete page")
    require(
        seen == set(map(int, pages)) - set(r["view"]["skip"]), f"page coverage {book}"
    )
    (OUT / (book + ".pane.tmp")).replace(OUT / (book + ".pane.gz"))
    print(book, total, flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    with ProcessPoolExecutor(4) as pool:
        list(
            pool.map(
                export,
                sys.argv[1:]
                or [
                    f.name.split(".")[0]
                    for f in sorted(
                        OUT.glob("*.rows.gz"), key=lambda p: p.stat().st_size
                    )
                    if not (OUT / f.name.replace(".rows.", ".pane.")).exists()
                ],
            )
        )
