from pathlib import Path
import sqlite3,json,collections
db=sqlite3.connect('file:work/dictionary-20261213T020208Z/definitions.sqlite?immutable=1',uri=True)
res={}
for lang in ['en','fr','de','es','it']:
 lemmas={r[0] for r in db.execute('select distinct lemma from dict_entries where lang=?',(lang,))}
 dead=collections.defaultdict(list);freq=collections.Counter();one_hop={};good=set();samples=[]
 for f,w in db.execute('select form,lemma from dict_forms where lang=?',(lang,)):
  if w not in lemmas:
   dead[f].append(w);freq[w]+=1
 for w in freq:
  for (target,) in db.execute('select lemma from dict_forms where lang=? and form=?',(lang,w)):
   if target in lemmas:one_hop[w]=target;break
 for f in dead:
  if f not in lemmas and not any(t in lemmas for t, in db.execute('select lemma from dict_forms where lang=? and form=?',(lang,f))):
   good.add(f)
   if len(samples)<10 and f.isalpha() and any(w in one_hop for w in dead[f]):samples.append([f,[(w,one_hop.get(w)) for w in dead[f]]])
 res[lang]=dict(forms_total=len(dead),no_definition=len(good),via_chain=sum(any(w in one_hop for w in dead[f]) for f in good),chains=samples,common=freq.most_common(6))
 print(lang,str(res[lang])[:230],flush=True)
 Path(__file__).with_name('orphans.json').write_text(json.dumps(res,ensure_ascii=False,indent=2))
