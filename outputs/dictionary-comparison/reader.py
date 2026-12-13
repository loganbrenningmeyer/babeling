import json,gzip,sqlite3,collections,random,sys,time,statistics
from pathlib import Path
from babeling_nlp import define
out=Path(__file__).parent
root=Path(Path('~/.config/babeling/catalog-mirror').expanduser().read_text().strip()).parent
stats=collections.defaultdict(collections.Counter)
rng=random.Random(20261212)
books=json.loads((root/'releases.json').read_text())
pages=0
for book in sorted(books):
 folder=root/book
 files=sorted((folder/'pages').glob('*.json.gz'))
 for file in rng.sample(files,min(10,len(files))):
  r=json.load(gzip.open(file));pages+=1
  for key,v in r['alignments'].items():
   if not v:continue
   a,b=key.split('-')
   for l,ref,side in [(a,b,'src'),(b,a,'tgt')]:
    stats[(l,ref)].update(w.lower() for w in v[side]['words'] if any(x.isalpha() for x in w))
print('Sample',len(books),pages,[(k,sum(v.values())) for k,v in stats.items()],flush=True)
dbs=[sqlite3.connect('file:'+p+'?immutable=1',uri=True) for p in ['work/storage-rehearsal-2026-12-12/definitions-railway-build.sqlite','work/dictionary-20261213T020208Z/definitions.sqlite']]
timing=[[],[]]
total={}
for l in ['fr','it','de','es','en']:
 refs=[r for lang,r in stats if lang==l]
 keys=list(set().union(*(stats[l,r] for r in refs)));keys.sort();rng.shuffle(keys)
 results={r:collections.Counter() for r in refs}
 regress=[]
 for i,w in enumerate(keys):
  both=[None,None]
  for j in ([0,1] if i%2 else [1,0]):
   cur=dbs[j].cursor()
   t=time.perf_counter_ns()
   c=define.get_lemma_entries(define.get_lemmas(w,l,cur),l,cur,None)
   timing[j].append((time.perf_counter_ns()-t)/1e6)
   both[j]=c
  if both[0] and not both[1]:regress.append((sum(stats[l,r][w] for r in refs),w))
  for r in refs:
   n=stats[l,r][w]
   if not n:continue
   row=results[r];row['n']+=n;row['types']+=1
   previous={}
   for tag,c in zip(('old','new'),both):
    ref=[x for x in c if x['gloss_lang']==r]
    pv=define.dictionary_preview(c,r) or {}
    vals=dict(hit=bool(c),ref=bool(ref),preview=bool(pv.get('gloss')),metadata=bool(pv),multi=len({x['gloss_lang'] for x in c})>1,ref_agree=bool((define.dictionary_preview(ref,r) or {}).get('gloss')))
    row[tag+'_candidates']+=n*len(c)
    row[tag+'_chars']+=n*len(json.dumps([{**x,'glosses':x['glosses'][:10]} for x in c],ensure_ascii=False))
    for k,v in vals.items():
     row[tag+'_'+k]+=n*v
     if previous and previous[k]!=v:row[('gain_' if v else 'loss_')+k]+=n
    previous=vals
 for r,d in results.items():total[l+'-'+r]=dict(d)
 print(l,len(keys),sorted(regress,reverse=True)[:6],flush=True)
 (out/'reader.json').write_text(json.dumps(dict(pages=pages,books=len(books),results=total,latency=[dict(n=len(t),p50=statistics.median(t),p95=statistics.quantiles(t,n=100)[94]) for t in timing]),indent=2))
