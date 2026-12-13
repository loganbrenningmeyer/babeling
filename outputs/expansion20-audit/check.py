import json,re
from pathlib import Path
root=Path('../../work/expansion20/bundles')
read=lambda f:json.loads(f.read_bytes())
files=sorted(root.glob('*/.translation-review/*.json'))
def case(f):
 d=f.parents[1];n,l=f.stem.split('-');s=read(d/'manifest.json')['source'];pg=d/'pages'/n
 return d.name,int(n),s,l,pg,read(f)
def lines(o):
 return {f"p{p['par_id']+1}s{a['sent_id']+1}":a['target'] for p in o['paragraphs'] for a in p['sentences']}
if __name__=='__main__':
 for i,f in enumerate(files):
  b,n,s,l,pg,x=case(f)
  print(i,b,n,s,l,x['reason'][:165].replace('\n',' '),list(x.get('findings',{}))[:5])
 d=root/'trois-contes';print(read(d/'.book-review.json')['reason'][:480],list((d/'.pending-span-audit').glob('*')))
