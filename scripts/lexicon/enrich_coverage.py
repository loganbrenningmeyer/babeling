"""In-memory retrieval projection. No generation, publication or alignment."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import gzip
import json
import sys

from babeling_nlp import define, arabic_lookup, preview_ranking
from api.services.segmenter import get_segmenter
from .enrich import LANGS, SCOPES, readonly

ROOT = Path("work/enrichment")
OUT = Path("outputs/catalog-enrichment/pairs")
MARK = "__planned_gloss__"


def inputs(lang):
    seg = get_segmenter(lang)
    corpus = Counter()
    lines = Path(f"outputs/alignment-expansion/pud/{lang}.txt").read_text().splitlines()
    for line in lines:
        if not line.startswith("# text = "):
            continue
        words, gaps = seg.tokenize_with_spaces(line[9:])
        tags = preview_ranking.tag(lang, words, gaps)
        for word, tag in zip(words, tags, strict=True):
            if any(c.isalpha() for c in word):
                corpus[word, tag[0], tag[1]] += 1
    yield "pud", corpus
    if lang not in ("ar","ko"):
        with gzip.open(ROOT/f"catalog/{lang}.json.gz","rt") as f:
            counts = Counter()
            for book in json.load(f).values():
                counts.update(book)
        with gzip.open(ROOT/f"catalog/{lang}.tags.gz","rt") as f:
            tags = json.load(f)
        yield "catalog", {(w,tags[w][1],tags[w][0].casefold()):n for w,n in counts.items()}


def evaluate(lang):
    db = readonly(Path("work/korean-reader/definitions.sqlite"))
    plan = readonly(ROOT/"shelf.sqlite")
    db.execute("PRAGMA temp_store=MEMORY")
    db.execute("CREATE TEMP TABLE extra AS SELECT * FROM main.dict_entries LIMIT 0")
    rows = plan.execute(f"""SELECT lemma,pos,spelling,targets,min(id) FROM seed s
        WHERE lang=? AND {SCOPES['focused']} GROUP BY lemma,pos,spelling,targets""",(lang,))
    stub = json.dumps([dict(ordinal=0,gloss=MARK)])
    db.executemany("INSERT INTO extra VALUES(?,?,?,?,?,?,NULL,?)",
        ((lang,key,pos,target,-uid,word,stub) for key,pos,word,targets,uid in rows for target in targets.split()))
    db.execute("CREATE INDEX temp.hit ON extra(lang,lemma)")
    db.execute("CREATE TEMP VIEW dict_entries AS SELECT * FROM main.dict_entries UNION ALL SELECT * FROM extra")
    cur = db.cursor()

    @lru_cache(maxsize=30000)
    def fetch(word):
        result = []
        for ref in ([None,"ko"] if lang!="ko" else [None]):
            for entry in define.lookup_candidates(cur,word,lang,1,reference=ref):
                result.append((entry["gloss_lang"],entry["pos"],entry["senses"][0]["gloss"]==MARK))
        return result

    report = {}
    for source, counts in inputs(lang):
        before, after = Counter(), Counter()
        for (word,tag,lemma),n in counts.items():
            form = define.reader_word(word,lang).replace("’","'")
            keys = arabic_lookup.keys(form) if lang=="ar" else [form]
            direct = [row for key in keys for row in fetch(key)]
            extra = fetch(lemma) if lemma and lemma!=form and lang!="ar" else []
            hits = set()
            for ref,pos,new in direct:
                if ref=="ar" and lang!="ko" and tag in preview_ranking.POS:
                    if pos not in preview_ranking.POS[tag] and not (pos=="unknown" and tag in preview_ranking.CONTENT):
                        continue
                hits.add((ref,new))
            for ref,pos,new in extra:
                if lang=="ko" or ref=="ko" or (ref=="ar" and (tag not in preview_ranking.POS
                    or pos in preview_ranking.POS[tag] or (pos=="unknown" and tag in preview_ranking.CONTENT))):
                    hits.add((ref,new))
            for ref in {r for r,_ in hits}:
                after[ref]+=n
                if (ref,False) in hits:
                    before[ref]+=n
        report[source] = {ref:[before[ref],after[ref],sum(counts.values())] for ref in LANGS if ref!=lang}
        print(lang,source,report[source],flush=True)
    (OUT/f"{lang}.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    evaluate(sys.argv[1])
