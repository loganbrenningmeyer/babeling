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
tests['fr']+=' travaille travaillais reçu prendraient mangées cheveux chevaux yeux aux beaux vais allait sommes avaient abaisser'
tests['en']+=' geese feet mice took written takes written women gave did were running dogs'
tests['de']+=' wurde war ging gingen gingen geschrieben männer bücher kinder läuft sind'
tests['es']+=' somos voy hice fueron niños mejores tienen hablando íbamos'
tests['it']+=' siamo vado detto fatto andiamo uomini case erano'
counts={};missing=mixed-good-bad.keys()
for l,words in tests.items():
 for w in words.split():
  before={v for (v,) in db.execute('select lemma from dict_forms where lang=? and form=?',(l,w))}
  after={v for v in before if key(l,w,v) in good}
  counts[l+' '+w]=[len(before),len(after),sorted(after)[:14]]
  assert all(key(l,w,v) in good or key(l,w,v) in bad for v in before)
for k in sorted(missing):
 l,t,w=k.decode().split('\0')
 if w!=t and len(provenance[l])<15 and db.execute('select 1 from dict_entries where lang=? and lemma=?',(l,w)).fetchone():provenance[l].append([t,w])
for k in ('fr je','fr père','fr ai','fr suis','fr avoir','en i','en went','en you','en more','de haben','de sein','de der','it avere','it essere','es yo','es fui'):
 l,t=k.split()
 assert all(key(l,t,w) in good for w, in db.execute('select lemma from dict_forms where lang=? and form=?',(l,t)) if key(l,t,w) not in bad)
removed=Counter(v for k,v in bad.items() if k not in good)
assert len(good)+sum(removed.values())==16722013,(len(good),removed)
result=dict(kept=len(good),removed=removed,protected=len(bad)-sum(removed.values()),missing=len(missing),mixed=len(mixed),cases=counts,ipa=seen_ipa,case=case,case_examples=case_examples,mixed_examples=provenance,examples=examples)
(out/'replay.json').write_bytes(j.dumps(result,option=j.OPT_INDENT_2))
print(removed,flush=True)
