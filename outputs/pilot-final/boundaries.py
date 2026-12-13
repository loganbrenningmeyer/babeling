import os,json,gzip
from pathlib import Path
from collections import Counter
d=Path(os.environ['D']);o=Path(__file__).parent
events=json.load(open('outputs/catalog-boundary-followup/decisions.json'))
compact=lambda t:''.join(t.split())
for b in set(e['book'] for e in events):
 text=[];cuts=set();count=0
 for f in sorted((d/b/'pages').glob('*.gz')):
  p=json.load(gzip.open(f));src=next(iter(p['documents'].values()))['original_lang']
  k,a=next(iter(p['alignments'].items()));pane=a['src' if k.startswith(src) else 'tgt']
  for i in sorted(pane['sentToWordIds'],key=int):
   t=compact(''.join(pane['words'][j] for j in pane['sentToWordIds'][i]));text.append(t);count+=len(t);cuts.add(count)
 text=''.join(text)
 for e in events:
  if e['book']!=b:continue
  ctx=e['context'];m=e['match'];s=35 if e['kind']=='es_after' else 64
  i=ctx.rfind(m,0,s+len(m));j=text.find(compact(ctx))
  if i<0 or j<0 or text.find(compact(ctx),j+1)>=0:e['result']='locate';continue
  lo=j+len(compact(ctx[:i]));hi=lo+len(compact(m))
  if e['kind']=='es_after':ok=hi in cuts
  elif e['wanted']:ok=hi-1 in cuts
  elif e['kind'].endswith('title'):ok=hi not in cuts
  else:ok=not any(t in cuts for t in range(lo+1,hi+1))
  e['result']='pass' if ok else 'review'
print(Counter(x['result'] for x in events));print([(x['book'],x['kind'],x['match']) for x in events if x['result']!='pass'][:7])
(o/'boundaries.json').write_text(json.dumps(events,ensure_ascii=False))
