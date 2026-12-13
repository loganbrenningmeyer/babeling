import sqlite3,json,sys,os,hashlib
from pathlib import Path
out=Path(__file__).parent
for source,path in [('prod',Path('work/storage-rehearsal-2026-12-12/definitions-railway-build.sqlite')),('new',Path('work/dictionary-20261213T020208Z/definitions.sqlite'))]:
 c=sqlite3.connect(path.resolve().as_uri()+'?immutable=1',uri=True)
 r=dict(bytes=path.stat().st_size)
 with path.open('rb') as f:r['hash']=hashlib.file_digest(f,'sha256').hexdigest()
 for table in ['dict_entries','dict_forms','dict_form_entries']:
  r[table]=c.execute('select count(*) from '+table).fetchone()[0]
 r['headwords']=c.execute('select count(*) from (select distinct lang,lemma from dict_entries)').fetchone()[0]
 r['lexemes']=c.execute('select count(*) from (select distinct lang,lemma,pos from dict_entries)').fetchone()[0]
 r['editions']=dict(c.execute('select gloss_lang,count(*) from dict_entries group by gloss_lang'))
 r['languages']={l:c.execute('select count(distinct lemma), count(*),sum(json_array_length(senses_json)),sum(ipa is not null) from dict_entries where lang=?',(l,)).fetchone() for l in 'en fr de es it'.split()}
 r['senses']=c.execute('select sum(json_array_length(senses_json)) from dict_entries').fetchone()[0]
 print(source,r,flush=True)
 (out/(source+'.json')).write_text(json.dumps(r,indent=2))
