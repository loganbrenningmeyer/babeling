import csv,json
from collections import Counter
from pathlib import Path
from api.services.translation_pipeline import build_translation_request
from api.services.segmenter import get_segmenter

cases=[('candide',15,'hautbois','fr'),('tour-du-monde',247,'Celui-ci','fr'),
       ('una-donna',250,'ch’io','it'),('pinocchio',60,'due specie:','it'),
       ('cyrano-de-bergerac',63,'Neuvil.','fr'),('faust',36,'Grundtext','de')]
for book,p,n,lang in cases:
    root=Path('work/catalog-parser-backfill-v2/bundles')/book
    lp=json.loads((root/'layout.json').read_text())['pages']
    text=next(b['text'] for page in lp if p in page['catalog_pages'] for b in page['blocks'] if n in (b.get('text') or ''))
    seg=get_segmenter(lang)
    req=build_translation_request(text,lang)
    sentences=[s.source for par in req.paragraphs for s in par.sentences]
    words=seg.split_words(text)
    pieces=[w for s in sentences for w in seg.split_words(s)]
    print(book,p,'token indices match',pieces==words,[(s[max(0,s.index(n)-45):s.index(n)+100]) for s in sentences if n in s],flush=True)
    assert pieces==words and any(n in s for s in sentences)
stats=Counter()
with open('outputs/sentence-split-evaluation/fixtures.tsv') as src:
 for lang,name,marked in csv.reader(src,delimiter='\t'):
    text=marked.replace('|',' ')
    seg=get_segmenter(lang)
    parts=seg.split_sents(text)
    stats['pass' if marked.split('|')==parts else 'fail']+=1
    if parts!=marked.split('|'):print('fixture difference',lang,name)
print(stats)
