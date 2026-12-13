import json, gzip, sqlite3, collections, random, sys, time, statistics
from pathlib import Path
from babeling_nlp import define

out = Path(__file__).parent
root = Path(
    Path("~/.config/babeling/catalog-mirror").expanduser().read_text().strip()
).parent
stats = collections.defaultdict(collections.Counter)
rng = random.Random(20261212)
books = json.loads((root / "releases.json").read_text())
pages = 0
for book in sorted(books):
    folder = root / book
    files = sorted((folder / "pages").glob("*.json.gz"))
    for file in rng.sample(files, min(10, len(files))):
        r = json.load(gzip.open(file))
        pages += 1
        for key, v in r["alignments"].items():
            if not v:
                continue
            a, b = key.split("-")
            for l, ref, side in [(a, b, "src"), (b, a, "tgt")]:
                stats[(l, ref)].update(
                    w.lower() for w in v[side]["words"] if any(x.isalpha() for x in w)
                )
print(
    "Sample",
    len(books),
    pages,
    [(k, sum(v.values())) for k, v in stats.items()],
    flush=True,
)

paths = {
    "prod": "work/storage-rehearsal-2026-12-12/definitions-railway-build.sqlite",
    "first": "work/dictionary-20261213T020208Z/definitions.sqlite",
    "improved": "work/lexicon-v3-final/definitions.sqlite",
}
summary = {}
comparisons = {}
for tag, path in paths.items():
    if tag == "improved":
        for _ in range(240):
            if Path(path).is_file():
                break
            time.sleep(1)
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?immutable=1", uri=True)
    data = {}
    timing = []
    samples = {}
    for lang in "en fr es de it".split():
        refs = [r for l, r in stats if l == lang]
        words = sorted(set().union(*(stats[lang, r] for r in refs)))
        random.Random(20261212).shuffle(words)
        rows = {ref: collections.Counter() for ref in refs}
        for w in words:
            cur = db.cursor()
            t = time.perf_counter_ns()
            lemmas = define.get_lemmas(w, lang, cur)
            entries = define.get_lemma_entries(lemmas, lang, cur, None)
            timing.append((time.perf_counter_ns() - t) / 1e6)
            size = len(
                json.dumps(
                    [{**c, "glosses": c["glosses"][:10]} for c in entries],
                    ensure_ascii=False,
                )
            )
            for ref in refs:
                n = stats[lang, ref][w]
                if not n:
                    continue
                subset = [x for x in entries if x["gloss_lang"] == ref]
                pv = define.dictionary_preview(entries, ref) or {}
                flags = dict(
                    hit=bool(entries),
                    ref=bool(subset),
                    instant=bool(pv.get("gloss")),
                    metadata=bool(pv),
                    ref_only=bool(
                        (define.dictionary_preview(subset, ref) or {}).get("gloss")
                    ),
                    large=len(entries) > 100,
                    huge=len(entries) > 1000,
                )
                for key, v in dict(n=1, chars=size, rows=len(entries), **flags).items():
                    rows[ref][key] += n * v
                k = (lang, ref, w)
                if tag == "first":
                    comparisons[k] = flags
                if tag == "improved":
                    for metric in ("hit", "ref", "instant"):
                        if flags[metric] != comparisons[k][metric]:
                            direction = "gain" if flags[metric] else "loss"
                            rows[ref][metric + "_" + direction] += n
                            if direction == "loss":
                                samples.setdefault(
                                    lang + "-" + ref + "-" + metric, []
                                ).append((n, w))
        print(tag, lang, flush=True)
        for ref in refs:
            data[lang + "-" + ref] = rows[ref]
    db.close()
    summary[tag] = dict(
        pairs=data,
        p50=statistics.median(timing),
        p95=statistics.quantiles(timing, n=100)[94],
        types=len(timing),
        bytes=Path(path).stat().st_size,
        losses={k: sorted(v, reverse=True)[:30] for k, v in samples.items()},
    )
(out / "v3-metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
