from check import *
d=Path('../../work/run2-review')
for f in sorted((d/'extra').glob('*.json')):
 b,n,l=f.stem.rsplit('-',2);pg=root/b/'pages'/n.zfill(5);q=pg/(l+'.json')
 if not q.exists():continue
 a=lines(read(q));t=lines(read(f))
 print(b[:4],n,l,','.join(k+' '+str(len(a[k]))+'>'+str(len(t[k])) for k in t if a[k]!=t[k]))
