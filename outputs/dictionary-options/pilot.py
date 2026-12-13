import json,gzip,sqlite3,collections,random,sys,time,statistics
from pathlib import Path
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
import csv
freq=stats['fr','en']
normalize=lambda w:w.lower().replace('’',"'")
checks=[a for a in csv.DictReader(open('outputs/dictionary-import-audit/checks.csv')) if a['language']=='fr']
words=set(freq)|{x['form'] for x in checks}
m=collections.defaultdict(set)
for i,line in enumerate(open('work/dict-options/fr.csv')):
 if i<15:continue
 x=line.rstrip().split(';')
 if len(x)<10:continue
 if x[0]:lemma=normalize(x[0])
 m[lemma].add(lemma)
 if x[9]:m[normalize(x[9])].add(lemma)
db=sqlite3.connect('file:work/dictionary-20261213T020208Z/definitions.sqlite?immutable=1',uri=True)
w={}
for f in words:
 w[f]=set(a for a, in db.execute("select lemma from dict_forms where lang='fr' and form=?",(f,)))
 if db.execute("select 1 from dict_entries where lang='fr' and lemma=?",(f,)).fetchone():w[f].add(f)
def canonical(v):return normalize(v).replace('œ','oe')
for f in words:
 w[f]={canonical(v) for v in w[f]}|{canonical(v) for v, in db.execute("select lemma from dict_forms where lang='fr' and form=?",(normalize(f),))}
 if db.execute("select 1 from dict_entries where lang='fr' and lemma=?",(normalize(f),)).fetchone():w[f].add(normalize(f))
m2={f:{canonical(v) for v in m[normalize(f)]} for f in words}
heads={canonical(v) for v, in db.execute("select distinct lemma from dict_entries where lang='fr'")}
r={}
for label,lookup in [('Rebuild',w),('Morphalou',m2),('Fallback',{f:m2[f] if m2[f]&heads else w[f] for f in words})]:
 r[label]=[sum(v for k,v in freq.items() if lookup[k]&heads),sum(bool(lookup[k]&heads) for k in freq)]
 for kind in ('keep','exclude'):
  matches=[x['form'] for x in checks if x['expected']==kind and canonical(x['lemma']) in lookup[x['form']]]
  print(label,kind,matches);r[label].append(len(matches))
 print(label,{x:sorted(lookup[x])[:6] for x in ['ai','je','suis','n’','yeux']})
print(r,sum(freq.values()),len(freq),pages)
r['total']=[sum(freq.values()),len(freq),20,5]
(out/'pilot.json').write_text(json.dumps(r))
