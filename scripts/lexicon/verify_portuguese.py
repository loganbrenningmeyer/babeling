"""Measure V3 lookup availability on frozen reader tokens. No model calls."""

from collections import Counter
from contextlib import closing
from functools import lru_cache
import csv
import json
from pathlib import Path
import sqlite3
import sys
from babeling_nlp import define, korean_lookup, preview_ranking
from .portuguese import PARTNERS, INPUT, BASE, PIN
from .stage import checksum


def verify(db):
    # Every previously published table is compared against the read-only baseline.
    db.execute(
        "ATTACH DATABASE ? AS base", (BASE.resolve().as_uri() + "?mode=ro&immutable=1",)
    )
    for (table,) in db.execute(
        "SELECT name FROM base.sqlite_master WHERE type='table'"
    ):
        assert table in {
            "dict_entries",
            "dict_form_entries",
            "ar_reading",
            "manifest",
            "korean_sources",
            "japanese_sources",
        }
        condition = {
            "dict_entries": "lang!='pt' AND gloss_lang!='pt'",
            "dict_form_entries": "lang!='pt'",
        }.get(table, "1")
        n = db.execute(f"SELECT count(*) FROM base.{table}").fetchone()[0]
        assert (
            db.execute(
                f"SELECT count(*) FROM main.{table} WHERE {condition}"
            ).fetchone()[0]
            == n
        )
        # Sorted primary-key streams avoid a second copy of the database.
        cols = sorted(
            (r[5], r[1]) for r in db.execute(f"PRAGMA main.table_info({table})") if r[5]
        )
        order = ",".join(x[1] for x in cols) or "rowid"
        a = db.execute(f"SELECT * FROM base.{table} ORDER BY {order}")
        b = db.execute(f"SELECT * FROM main.{table} WHERE {condition} ORDER BY {order}")
        if not all(x == y for x, y in zip(a, b, strict=True)):
            raise ValueError(table)
        print("unchanged", table, n, flush=True)


def evaluate(db, out):
    cur = db.cursor()
    rows = []
    misses = []
    corpora = {}
    inverse = set(
        i
        for i, in cur.execute(
            "SELECT source_id FROM dict_entries WHERE (lang='pt' OR gloss_lang='pt') AND json_extract(senses_json,'$[0].priority')=2"
        )
    )
    for sample in ["pt", *PARTNERS, "dom"]:
        lang = "pt" if sample == "dom" else sample
        data = json.loads((INPUT / f"tokens-{sample}.json").read_text())
        counts = data.pop("counts")
        assert checksum(Path(data["source"])) == data["sha256"]
        corpora[sample] = data
        for ref in PARTNERS if lang == "pt" else ["pt"]:

            @lru_cache(maxsize=40000)
            def fetch(form):
                return define.lookup_candidates(cur, form, lang, 10, reference=ref)

            result = Counter()
            gap = Counter()
            for word, *tag, n in counts:
                result["tokens"] += n
                form = define.reader_word(word, lang).replace("’", "'")
                candidates = korean_lookup.candidates(fetch, form, lang, tag)
                card = preview_ranking.rank(candidates, tag, [], ref)
                surface = bool(fetch(form))
                result["surface"] += n * surface
                if card and card["meanings"]:
                    result["hits"] += n
                    ids = [int(m["id"].split(":")[1]) for m in card["meanings"]]
                    if any(i not in inverse for i in ids):
                        result["direct"] += n
                    else:
                        result["reverse_only"] += n
                else:
                    gap[word] += n
            rows.append(
                dict(
                    sample="Dom Casmurro" if sample == "dom" else "PUD",
                    reading=lang,
                    reference=ref,
                    **{
                        k: result[k]
                        for k in ["tokens", "surface", "hits", "direct", "reverse_only"]
                    },
                    coverage_pct=round(100 * result["hits"] / result["tokens"], 3),
                )
            )
            print(rows[-1], flush=True)
            misses.extend((sample, lang, ref, w, n) for w, n in gap.most_common(100))
    (out / "corpora.json").write_text(json.dumps(corpora, indent=2))
    with (out / "coverage.csv").open("w") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    with (out / "missing.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["sample", "reading", "reference", "form", "count"])
        w.writerows(misses)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    path = folder / "definitions.sqlite"
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    manifest = json.loads((folder / "manifest.json").read_text())
    if checksum(path) != manifest["sha256"] or manifest["base"] != PIN:
        raise ValueError("Release mismatch")
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        if "--compare" in sys.argv:
            verify(db)
        else:
            evaluate(db, out)
