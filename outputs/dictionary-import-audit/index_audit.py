import json,sqlite3,unicodedata,collections
from pathlib import Path
db=sqlite3.connect('file:work/dictionary-20261213T020208Z/definitions.sqlite?immutable=1',uri=True)
out=Path('outputs/dictionary-import-audit')
result={}
for lang in ['en','fr','de','es','it']:
 lemmas={r[0] for r in db.execute('select distinct lemma from dict_entries where lang=?',(lang,))}
 count=collections.Counter();samples=[]
 for form,lemma in db.execute('select form,lemma from dict_forms where lang=?',(lang,)):
  count['total']+=1
  if lemma not in lemmas:
   count['no_target']+=1
   if len(samples)<12 and form.isalpha():samples.append((form,lemma))
  if form==lemma:count['self']+=1
  if form!=form.strip():count['space']+=1
  if unicodedata.normalize('NFC',form)!=form:count['nfc']+=1
 for w in lemmas:
  if w!=w.strip():count['lemma_space']+=1
  if unicodedata.normalize('NFC',w)!=w:count['lemma_nfc']+=1
  if "'" in w and w.replace("'","’") in lemmas:count['apostrophe']+=1
 count['lemmas']=len(lemmas)
 print(lang,count,samples[:2],flush=True)
 result[lang]=[count,samples]
 (out/'index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
