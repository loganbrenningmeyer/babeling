from pathlib import Path
import sqlite3,json
out=Path(__file__).parent
db=sqlite3.connect('file:work/storage-rehearsal-2026-12-12/definitions-railway-build.sqlite?immutable=1',uri=True)
db.execute("ATTACH 'file:work/dictionary-20261213T020208Z/definitions.sqlite?immutable=1' AS newer")
res={}
for lang in 'fr es it de en'.split():
 def collect(schema):
  data={}
  for w,gl in db.execute(f"SELECT lemma,gloss_lang FROM {schema}.dict_entries WHERE lang=?",(lang,)):
   data[w]=data.get(w,0)|1<<['en','fr','de','es','it'].index(gl)
  return data
 a=collect('main');b=collect('newer')
 res[lang]=dict(gain=len(b.keys()-a.keys()),loss=len(a.keys()-b.keys()),editions={g:[sum(bool(v&1<<i) for v in d.values()) for d in (a,b)] for i,g in enumerate(['en','fr','de','es','it'])},multi=[sum(v.bit_count()>1 for v in d.values()) for d in (a,b)])
 print(lang,res[lang],flush=True)
 (out/'census.json').write_text(json.dumps(res,indent=2))
 del a,b
