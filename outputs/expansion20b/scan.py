from check import *
hits=[];caps=[]
for b in sorted(root.iterdir()):
 if not b.is_dir():continue
 m=read(b/'manifest.json')
 for p in sorted((b/'pages').glob('*/'+m['source']+'.json')):
  a=lines(read(p))
  for k,v in a.items():
   if re.match(r'^[«“"„]*[A-Z] [A-Z]{1,6}\b[ ,]+[a-z]',v):caps.append([b.name,int(p.parent.name),k,v[:60]])
  for l in m['languages'][1:]:
   f=p.with_name(l+'.json')
   if not f.exists():continue
   t=lines(read(f))
   for k,v in a.items():
    if len(v)>=40 and len(t[k])<len(v)*.20 or len(v)<9 and len(t[k])>=65:
     hits.append([b.name,int(p.parent.name),k,l,v,t[k]])
Path('scan.json').write_text(json.dumps([hits,caps],ensure_ascii=False))
from collections import Counter
print(len(hits),len(caps),Counter(x[0] for x in caps))
for r in hits[:20]:print(*r[:4],r[4][:26],r[5][:26])
