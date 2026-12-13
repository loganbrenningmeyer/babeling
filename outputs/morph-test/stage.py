import json,sqlite3,pathlib
db=sqlite3.connect('sample.sqlite')
db.execute("CREATE TABLE links(lang text,form text,lemma text,evidence text,has_entry integer,primary key(lang,form,lemma)) without rowid")
for file in pathlib.Path('.').glob('*.export'):
 db.executemany("insert into links values (?,?,?,?,?)",(json.loads(line) for line in file.open()))
db.commit()
print(db.execute("pragma quick_check").fetchall())
print(db.execute("select lang,count(*),count(distinct form) from links group by lang").fetchall())
for lang,f in [('fr','ai'),('fr','suis'),('fr','je'),('de','haben'),('es','fui'),('en','went'),('it','sono')]:print(lang,f,db.execute("select lemma,evidence from links where lang=? and form=?",(lang,f)).fetchall())
