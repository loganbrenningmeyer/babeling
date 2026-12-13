"""Offline rules experiment. No production writes. Replay compact rows produced by scan.py."""
from pathlib import Path
import sqlite3,orjson as j
from isal import igzip
from collections import Counter,defaultdict
import re
root=Path('work/dict-audit')
out=Path(__file__).parent
def reject(ed,l,w,pos,f,t):
 tags=f.get('tags',[])
 if 'romanization' in tags:return 'romanization'
 if l=='fr' and t in ('avoir','être') and t!=w:
  if 'multiword-construction' in tags or (ed=='de' and pos in ('verb','phrase') and len(f)==1):return 'auxiliary'
  if w.startswith(t+' ') and 'infinitive' in tags:return 'phrase fragment'
 if ed=='de' and l=='fr' and t in ('hilfsverb','plural','singular') and pos=='verb':return 'person label'
 if 'table-tags' in tags or 'inflection-template' in tags or 'class' in tags:return 'table metadata'
 if 'auxiliary' in tags or 'Hilfsverb' in f.get('pronouns',[]):return 'auxiliary'
 if 'multiword-construction' in tags and '+ past participle' in t:return 'construction template'
 if t in {'-','–','—','?','(yo) ', '(yo)'}:return 'placeholder'
 if ed=='de':
  if f.get('pronouns') and t in {'fr':{'je','j’',"j'"},'en':{'i','you','we','they'},'es':{'yo'}}.get(l,()):return 'subject header'
  if l=='de' and (t=='höflichkeitsform' or re.fullmatch(r'(sg|pl)\. [123]\. pers\.',t)):return 'person label'
  if l=='it' and (t.startswith("und so geht's: http") or t in {'bitte hilf','die konjugation dieses verbs zu ergänzen.'}):return 'editing instruction'
 if ed=='it' and t in {'inserisci qui voce al plurale','plurale della parola'}:return 'editing instruction'
 if ed=='it' and l=='en' and t in ('more','most') and w not in ('many','much','more','most'):return 'degree marker'
 if l=='de' and pos in ('noun','name') and t in ('der','die','das','dem','den','des','ein','eine','eines','einer','einem','einen') and ('Article' in f.get('raw_tags',[]) or ed=='en' and ('canonical' in tags or 'definite' in tags)):return 'article'
 if 'équiv-pour' in f.get('source',''):return 'counterpart'
 return None
def key(l,t,w):return (l+'\0'+t+'\0'+w).encode()
db=sqlite3.connect('file:work/dictionary-20261213T020208Z/definitions.sqlite?immutable=1',uri=True)
def has(lang,w):
 return db.execute("select 1 from dict_entries where lang=? and lemma=?",(lang,w)).fetchone()
good=set();bad={};mixed=set();provenance=defaultdict(list)
seen_ipa=Counter();case=Counter();case_examples=[];examples=defaultdict(list)
tests={'fr':'je j’ avoir être ai n’ père travaille suis conseils travaillons étais','en':'i they you we more most ran went children better','de':'haben sein der die bin ging häuser','it':'avere essere sono andato','es':'yo fui casas'}
for ed in ['de','it','es','fr','en']:
 spelling={}
 with igzip.open(root/(ed+'.gz')) as src:
  for line in src:
   i,l,word,pos,cat,links,forms=j.loads(line);w=word.lower()
   if cat=='F':
    for a in links:
     k=key(l,w,a.lower())
     if ed=='it' and l!='it' and not has(l,a.lower()) and (has(ed,a.lower()) or db.execute("select 1 from dict_forms where lang=? and form=?",(ed,a.lower())).fetchone()):
      bad[k]='possible translation'
     else:good.add(k)
    continue
   if links:mixed.update(key(l,w,a.lower()) for a in links)
   if cat!='D':continue
   k=(l,w,pos)
   if k in spelling and spelling[k]!=word:
    if len(case_examples)<40:case_examples.append([ed,l,pos,spelling[k],word])
    case[ed]+=1
   spelling[k]=word
   for f in forms:
    if not f.get('form'):continue
    t=f['form'].lower();k=key(l,t,w)
    reason=reject(ed,l,w,pos,f,t)
    if reason:
     bad[k]=reason
     if len(examples[reason])<4:examples[reason].append([ed,i,l,word,f])
    else:good.add(k)
    if f.get('ipa') or f.get('ipas'):seen_ipa[ed]+=1
 print(ed,len(good),len(bad),len(mixed),flush=True)
db=sqlite3.connect('file:work/dictionary-20261213T020208Z/definitions.sqlite?immutable=1',uri=True)
import unicodedata
def norm(w):return unicodedata.normalize('NFC',w.lower().replace('’',"'").replace('œ','oe'))
for l in tests:
 words=j.loads(Path('work/morph-test/second/'+l+'.json').read_bytes())[0]
 m=defaultdict(set)
 for w in words:
  for t in {w,w.replace("'","’"),w.replace('oe','œ')}:
   for v, in db.execute("select lemma from dict_forms where lang=? and form=?",(l,t)):
    if key(l,t,v) in good:m[w].add(norm(v))
 Path('work/morph-test/'+l+'.clean').write_bytes(j.dumps({k:sorted(v) for k,v in m.items()}))
