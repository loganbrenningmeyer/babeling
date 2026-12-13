import sqlite3,json
from pathlib import Path
path=Path('work/dictionary-20261213T020208Z/definitions.sqlite')
target=Path('work/dictionary-recovery/five-lang-check.sqlite')
target.touch(exist_ok=False)
db=sqlite3.connect(target)
db.execute('pragma cache_size=-256000')
db.execute('pragma synchronous=OFF')
db.execute('pragma journal_mode=OFF')
db.execute("attach ? as full_db",(path.resolve().as_uri()+'?immutable=1',))
report={}
for name,sql in db.execute("select name,sql from full_db.sqlite_master where type in ('table','index') and sql is not null order by type desc").fetchall():
 db.execute(sql)
 if sql.startswith('CREATE TABLE'):
  db.execute(f"insert into {name} select * from full_db.{name} where lang in ('fr','es','de','it','en')")
  report[name]=db.execute(f'select count(*) from {name}').fetchone()[0]
 db.commit()
 print(name,target.stat().st_size,flush=True)
report['bytes']=target.stat().st_size
report['quick_check']=db.execute('pragma quick_check').fetchone()[0]
print(report)
Path(__file__).with_name('subset.json').write_text(json.dumps(report,indent=2))
