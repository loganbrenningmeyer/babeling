import sys,csv,json,sqlite3,unicodedata
from pathlib import Path
from collections import Counter
out=Path(__file__).parent
split=sys.argv[1]
db=sqlite3.connect('file:../dictionary-20261213T020208Z/definitions.sqlite?immutable=1',uri=True)
rows=[];miss={};lost={};examples={}
for l,primary in [('fr',['Morphalou']),('es',['Apertium']),('it',['Morph-it!','Apertium']),('en',['Apertium','WordNet']),('de',['Apertium','DWDSmor'])]:
 words,freq,gold,checks=json.load(open(('second/' if split=='second' else '')+l+'.json'))
 d=json.load(open(l+'.maps'));d.pop('heads')
 def norm(w):return unicodedata.normalize('NFC',w.lower().replace('’',"'").replace('œ','oe'))
 heads={norm(t) for t, in db.execute('select distinct lemma from dict_entries where lang=?',(l,))}
 d={name:{k:set(v) for k,v in m.items()} for name,m in d.items()}
 test=[(f,k,p) for f,k,p in gold if f!=k and p in ['VERB','AUX','ADJ','NOUN','ADV']]
 forms={}
 for w in words:
  forms[w]={norm(t) for s in {w,w.replace("'","’"),w.replace("oe","œ")} for t, in db.execute("select lemma from dict_form_entries where lang=? and form=?",(l,s)) if norm(t) in heads}
  if w in heads:forms[w].add(w)
 d['Explicit']=forms
 d['Specialists']={w:set.union(*(d[name].get(w,set()) for name in primary)) for w in words}
 d['Layered']={w:d['Specialists'][w] if d['Specialists'][w]&heads else forms[w] for w in words}
 d['Supplement']={w:d['Specialists'][w]|forms[w] for w in words}
 d['Proposed']={w:d['Specialists'][w]|(forms[w]-{w}) for w in words}
 if l=='en':
  for w,lemmas in {"'m":['be'],"'ve":['have'],"'s":['be','have'],"'re":['be'],"'ll":['will'],"'d":['have','would']}.items():
   if w in words:d['Proposed'][w].update(lemmas)
 for w in words:
  if not (d['Proposed'][w]&heads) and w in heads:d['Proposed'][w].add(w)
 clean=json.load(open(l+'.clean'))
 d['Cleaned']={w:set(clean.get(w,[]))|({w} if w in heads else set()) for w in words}
 d['WithHeadwords']={w:d['Proposed'][w]|({w} if w in heads else set()) for w in words}
 same=[f for f,k,p in gold if f==k and p in ['VERB','AUX','ADJ','NOUN','ADV']]
 for name,m in d.items():
  def get(w):return m.get(w,set())
  scores=Counter((k in get(w),len(get(w))) for w,k,p in test)
  n=len(test)
  a=sum(k in get(w) for w,k,p in test)
  b=sum({k}==get(w) for w,k,p in test)
  g=sum(k in get(w) and k in heads for w,k,p in test)
  c=sum(nw for w,nw in freq.items() if get(w)&heads)
  v=sum(freq.values())
  before=d['Rebuild']
  gain=sum(k in get(w) and k not in before.get(w,set()) for w,k,p in test)
  loss=sum(k not in get(w) and k in before.get(w,set()) for w,k,p in test)
  pos=[k for w,k,t in checks if t=='keep' and k not in get(w)]
  neg=[k for w,k,t in checks if t=='exclude' and k in get(w)]
  rows.append(dict(lang=l,source=name,n=n,correct=a,sole=b,unchanged=len(same),retained=sum(w in get(w) for w in same),wrong_only=sum(bool(get(w)) and k not in get(w) for w,k,p in test),unique=sum(k in get(w) for w,k in {(w,k) for w,k,p in test}),types=len({(w,k) for w,k,p in test}),linked=g,gain=gain,loss=loss,catalog=v,match=c,missed_controls=len(pos),bad_links=len(neg),wide=sum(nw for w,nw in freq.items() if len(get(w))>10)))
  print(l,name,n,*[round(x*100/n,2) for x in [a,b,g]],round(100*c/v,2),gain,loss,len(pos),len(neg),rows[-1]['wide'])
  if split=='second' and name=='WithHeadwords':
   with open(l+'.export','w') as stream:
    for f in sorted(freq):
     for k in sorted(get(f)):
      evidence=[s for s in primary if k in d[s].get(f,set())]
      if f==k and f in heads:evidence.append('headword')
      if k in forms[f] and k!=f:evidence.append('explicit form')
      print(json.dumps([l,f,k,','.join(evidence) or 'contraction rule',int(k in heads)],ensure_ascii=False),file=stream)
  if name in ['WithHeadwords','Specialists','Layered','Supplement','Proposed']:
   miss[l+name]=[(w,k,p,f,sorted(get(w))[:6]) for (w,k,p),f in Counter((w,k,p) for w,k,p in test if k not in get(w)).most_common(15)]
   lost[l+name]=[(w,k) for w,k,t in checks if t=='keep' and k not in get(w)]
   examples[l+name]={w:sorted(get(w)) for w,k,t in checks}
with open(out/(split+'.csv'),'w') as f:
 writer=csv.DictWriter(f,fieldnames=rows[0]);writer.writeheader();writer.writerows(rows)
(out/(split+'-exceptions.json')).write_text(json.dumps([miss,lost,examples],ensure_ascii=False,indent=2))
