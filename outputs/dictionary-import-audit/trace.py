from isal import igzip
from collections import Counter,defaultdict
from pathlib import Path
import orjson as j
out=Path(__file__).parent
watch={'fr':{'avoir','être','ai','père','n’','je'},'en':{'went','i','you','more'},'de':{'der','haben'},'es':{'yo','fui','casas'},'it':{'avere'}}
hits=defaultdict(list);mixed=defaultdict(list)
for ed in ['de','it','fr','es','en']:
 for line in igzip.open('work/dict-audit/'+ed+'.gz'):
  i,l,w,pos,cat,links,forms=j.loads(line)
  t=w.lower()
  if cat=='F' and t in watch[l]:
   hits[l+' '+t].append([ed,i,pos,links,'form_of'])
  if links and cat!='F' and t in ('gefallen','able','abdominales','telefonino','allen','bois','suis','aller','leaves','saw','better','lives','flies','does','réponds','book','casa','casas'):
   mixed[l+' '+t].append([ed,i,pos,links])
  for f in forms:
   if f.get('form','').lower() in watch[l]:
    hits[l+' '+f['form'].lower()].append([ed,i,pos,w,f])
 (out/'trace.json').write_bytes(j.dumps(mixed))
 Path('work/dict-audit/hits.json').write_bytes(j.dumps(hits))
 print(ed,flush=True)
