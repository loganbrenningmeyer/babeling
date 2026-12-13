from check import *
d=Path('../../work/run2-review')
for p in sorted((d/'second').glob('*.json')):
 for k,v in read(p)['issues'].items():
  b,n,l=p.stem.rsplit('-',2)
  print(b[:4],n,l,k,v[:96])
