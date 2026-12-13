from check import *
import sys
d=Path('../../work/run2-review')
for arg in sys.argv[1:]:
 ident,n,l,pat=arg.split(':')
 b=next(p for p in (d/'bundles').glob(ident+'*'));pg=b/'pages'/n.zfill(5)
 a,t=[lines(read(pg/(lang+'.json'))) for lang in (read(b/'manifest.json')['source'],l)]
 for k in t:
  if re.fullmatch(pat,k):print(k,a[k][:240],'|',t[k][:250])
