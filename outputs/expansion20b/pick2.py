from check import *
import sys
d=Path('../../work/run2-review')
for f in sorted((d/'checks').glob('*.json')):
 j=read(f)
 for issues in [j['local'],j['review']]:
  for p,w in issues.items():
   b,n,l=f.stem.rsplit('-',2);pg=d/'bundles'/b/'pages'/n.zfill(5)
   s=read(pg.parents[1]/'manifest.json')['source'];k=w.split(':')[0]
   if len(sys.argv)>1 and sys.argv[1] not in f.stem:continue
   print(b[:4],n,l,w[:80],lines(read(pg/(l+'.json'))).get(k,'')[:65])
