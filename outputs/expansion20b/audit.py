from check import *
from collections import Counter
stats={}
for f in sorted(root.glob('*/manifest.json')):
 d=f.parent;m=read(f);c=Counter()
 for i in range(m['pages']):
  pg=d/'pages'/f'{i+1:05}'
  names={f.stem for f in pg.glob('*.json')}
  missing=set(m['languages'])-names
  assert all((d/'.translation-review'/f'{i+1:05}-{l}.json').exists() for l in missing)
  for a,b in m['pairs']:
   assert (a+'-'+b not in names)==bool({a,b}&missing),(d,i,a,b)
   c['missing_pairs']+=int(a+'-'+b not in names)
  c['pages']+=1;c['held_pages']+=bool(missing);c['holds']+=len(missing)
  c['spans']+=len(list((d/'.pending-span-audit').glob(f'{i+1:05}-*.json')))
 c['span_pages']=len(set(x.stem.split('-')[0] for x in (d/'.pending-span-audit').glob('*.json')))
 stats[d.name]=dict(c)
print(sum(map(Counter,stats.values()),Counter()))
Path('counts.json').write_text(json.dumps(stats))
