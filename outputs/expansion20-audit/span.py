from check import *
from itertools import groupby
from collections import defaultdict,Counter
flags=defaultdict(dict)
for path in sorted(root.glob('*/.pending-span-audit/*.json')):
 d=path.parents[1];n,x,y=path.stem.split('-');p=d/'pages'/n
 a=read(p/(x+'-'+y+'.json'))
 for side,link in [('src','srcToTgt'),('tgt','tgtToSrc')]:
  for sid,ids in a[side]['sentToWordIds'].items():
   ids=[j for j in ids if any(c.isalnum() for c in a[side]['words'][j])]
   if any(not k and (len(g)>=8 or len(g)==len(ids)>=4) for k,g in [(k,list(g)) for k,g in groupby(ids,lambda j:str(j) in a['align'][link])]):
    row=flags[d.name,int(n),int(sid)]
    for lang in (x,y,read(d/'manifest.json')['source']):
     row[lang]=list(lines(read(p/(lang+'.json'))).values())[int(sid)]
if __name__=='__main__':
 print(len(flags))
 for i,((b,n,s),r) in enumerate(flags.items()):
  print(i,b[:5],n,s,' '.join(l+str(len(t)) for l,t in r.items()),list(r.values())[-1][:35])
