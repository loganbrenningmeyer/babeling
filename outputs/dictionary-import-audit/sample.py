import orjson as j,glob,zlib
from collections import Counter
from pathlib import Path
for p in sorted(Path("work/dict-audit").glob("??.gz")):
 b=zlib.decompressobj(31).decompress(p.open('rb').read(8000000))
 top=j.loads(Path('work/dict-audit/top.json').read_bytes())
 seen=set()
 for line in b.splitlines()[:-1]:
  i,l,w,pos,cat,links,forms=j.loads(line)
  for f in forms:
   t=f.get('form','').lower()
   if (l,t) not in seen and (t in dict(top[l][:15]) or t in ('haben','je','i','avoir','they','die','der','more','yo','avere','sein')):
    seen.add((l,t));print(p.stem,l,w,pos,str(f)[:180])
