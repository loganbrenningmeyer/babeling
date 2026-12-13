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
 counts=collections.Counter()
 events=[]
 freq=stats[l,refs[0]]
 for w in sorted(freq):
  n=freq[w]
  for j,db in enumerate(dbs):
   cur=db.cursor(); lemmas=define.get_lemmas(w,l,cur)
   entries=define.get_lemma_entries(lemmas,l,cur,None)
   sizes=len(entries)
   counts[str(j)+'_n']+=n
   counts[str(j)+'_over100']+=n*(sizes>100)
   counts[str(j)+'_over1000']+=n*(sizes>1000)
   counts[str(j)+'_direct']+=n*any(x['lemma']==w for x in entries)
   counts[str(j)+'_english']+=n*any(x['lemma']==w and x['gloss_lang']=='en' for x in entries)
   counts[str(j)+'_noisy']+=n*(len(lemmas)>10)
   events.append((j,n,w,sizes,len(lemmas)))
 for j in [0,1]:
  sizes=sorted(v for a,n,w,v,k in events if a==j for _ in range(n))
  counts[str(j)+'_sizes']=[statistics.median(sizes),sizes[int(.95*len(sizes))],sizes[int(.99*len(sizes))]]
  counts[str(j)+'_top']=sorted([(v*n,w,v,k,n) for a,n,w,v,k in events if a==j],reverse=True)[:6]
 total[l]=dict(counts)
 print(l,counts['1_top'][:3],flush=True)
 (out/'noise.json').write_text(json.dumps(total,indent=2))
