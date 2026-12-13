from pathlib import Path
from collections import Counter,defaultdict
import orjson as j,sys,re
from isal import igzip
from scripts import wiktionary as imp
base=Path('work/dictionary-20261213T020208Z')
out=Path('work/dict-audit')
ed=sys.argv[1]
pat=re.compile(rb'"lang_code":\s*"(en|fr|es|it|de)"')
c=Counter();examples=defaultdict(list)
def count(k,example):
 c[k]+=1
 if len(examples[k])<8: examples[k].append([i,l,w,pos,example])
with igzip.open(base/(ed+'-extract.jsonl.gz'),'rb') as src,igzip.open(out/(ed+'.gz'),'wb',compresslevel=1) as dst:
 for i,line in enumerate(src,1):
  if not pat.search(line):continue
  d=j.loads(line);l=d.get('lang_code')
  if l not in ('fr','it','es','de','en'):continue
  w=d.get('word','');pos=d.get('pos','')
  c['rows']+=1
  formpage=imp.is_valid_form(d)
  definition=not formpage and imp.is_valid_def(d)
  category='F' if formpage else 'D' if definition else 'X'
  c[category]+=1
  links=set()
  for s in d.get('senses',[]):
   tags=s.get('tags',[])
   if 'form-of' in tags:
    for a in s.get('form_of',[]):
     if a.get('word'):links.add(a['word'])
   if definition:
    g=s.get('glosses',[])
    if g:
     c['senses']+=1
     if len(g)>1:count('nested',g[:3])
     if 'form-of' in tags:count('form_gloss',g[:1])
     if 'no-gloss' in tags or 'empty-gloss' in tags:count('empty',g[:1])
     for e in s.get('examples',[]):
      if 'text' in e:
       c['examples']+=1
       if e.get('translation'):count('translations',[e['text'][:60],e['translation'][:60]])
    elif 'form-of' not in tags and 'no-gloss' not in tags:count('no_gloss',tags)
  if links and not formpage:count('mixed',sorted(links)[:4])
  if not definition and not formpage:count('skipped',str(d.get('senses',[])[:1])[:100])
  forms=d.get('forms',[]) if definition else []
  ipa=[(x.get('ipa'),x.get('form')) for x in d.get('sounds',[]) if x.get('ipa')]
  if ipa and category!='X':
   c['ipa']+=1
   chosen=imp.extract_def_ipa(d)
   if not chosen:count('ipa_skip',ipa[:3])
   elif all(f and f.lower()!=w.lower() for ip,f in ipa if ip.strip().strip('[]/\\')==chosen):count('ipa_other',[chosen,ipa[:4]])
  if len({x for x,y in ipa})>1 and category!='X':c['multipa']+=1
  if category=='D' and any('citazioni' in g or 'approfondimento' in g for s in d.get('senses',[]) for g in s.get('glosses',[])):count('markup',str(d['senses'][0])[:120])
  dst.write(j.dumps([i,l,w,pos,category,sorted(links),forms])+b'\n')
c['scanned']=i
(out/(ed+'.json')).write_bytes(j.dumps([c,examples]))
print(ed,c,flush=True)
