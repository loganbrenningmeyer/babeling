import sqlite3,hashlib,sys
db=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro&immutable=1',uri=True)
for table in ('dict_entries','dict_forms','dict_form_entries'):
 h=hashlib.sha256()
 for i,row in enumerate(db.execute('select * from '+table+' order by rowid'),1):
  h.update(repr(row).encode()+b'\n')
 print(table,i,h.hexdigest(),flush=True)
