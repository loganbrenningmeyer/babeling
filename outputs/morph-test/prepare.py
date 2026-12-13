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
import csv,unicodedata
def norm(w):return unicodedata.normalize('NFC',w.lower().replace('’',"'").replace('œ','oe'))
base=Path('work/morph-test')
for p in base.glob('*.conllu'):
 l=p.name[:2];freq=collections.Counter()
 for w,n in stats[l,'en' if l!='en' else 'fr'].items():freq[norm(w)]+=n
 gold=[]
 for line in p.read_text().splitlines():
  z=line.split('\t')
  if z[0].isdigit() and z[2]!='_' and any(c.isalpha() for c in z[1]):gold.append([norm(z[1]),norm(z[2]),z[3]])
 checks=[(norm(x['form']),norm(x['lemma']),x['expected']) for x in csv.DictReader(open('outputs/dictionary-import-audit/checks.csv')) if x['language']==l]
 words=set(freq)|{x[0] for x in gold+checks}
 (base/(l+'.json')).write_text(json.dumps([sorted(words),freq,gold,checks]))
 print(l,len(words),len(gold),sum(freq.values()),flush=True)
 if l=='de':(base/'german').write_text('\n'.join(sorted(words|{w.capitalize() for w in words}))+'\n')
