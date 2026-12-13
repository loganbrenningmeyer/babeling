from check import *
d=Path('../../work/run2-review')
for p in sorted((d/'final').glob('*.json')):
 for l,issues in read(p)['issues'].items():
  b,n=p.stem.rsplit('-',1)
  for k,v in issues.items():print(b,n,l,v[:190])
