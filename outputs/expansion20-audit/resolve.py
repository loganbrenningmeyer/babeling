from check import *
import build_catalog as build, repair_catalog as r, catalog_translation_validation as v
from contextlib import ExitStack
from hashlib import sha256
import fcntl,sys,shutil
dest=Path("recovery")
notes=Path("report.py").read_text().split('"""')[1].splitlines()
def digest(p):return sha256(p.read_bytes()).hexdigest()
def edit(i,t):
 def shift(key,split):
  keys=list(t)[list(t).index(key):]
  assert not t[keys[-1]] and split in t[key]
  for a,b in reversed(list(zip(keys[1:],keys[2:]))):t[b]=t[a]
  n=t[key].index(split)
  t[keys[1]]=t[key][n:].strip()
  t[key]=t[key][:n].strip()
 if i==0:t['p4s4']='Ich bitte diejenigen, die neben diesem Esel stehen, der so vollkommen iaht, sich von ihm zu entfernen, denn seine Huftritte müssen zwangsläufig tödlich sein.“'
 if i==2:shift('p9s4','On a journey')
 if i==5:t['p10s1']='«¡Ah!'
 if i==8:t['p8s3']='—'
 if i==10:t['p1s21']='Take heart!'
 if i==11:t.update(p1s1='LAS NOVELAS',p1s2='DEL SIGLO XX')
 if i==12:t['p11s1']='¿Supongo que ahora querrá ir al banco?»'
 if i==13:shift('p1s1','Just look at him.')
 if i==14:shift('p5s1','Women have great power.')
 if i==15:
  t['p1s5']=t['p1s5'].removesuffix('”')
  t['p1s7']='‘'+t['p1s7'][1:]
  t['p1s9']=t['p1s9'][1:]
 if i==16:t['p1s7']=t['p1s7'].replace('«','“').replace('».»','”.').replace('»','”')
 if i==18:t.update(p8s2='¡Vaya, si eso no es ingenioso!',p8s3='—exclamó sir Henry.')
 if i==20:t.update(p3s1='—Lleva armas, ¿verdad?',p8s1='—Siempre han ido juntos, ¿no es así?')
 if i==21:t['p3s2']=t['p3s2'].removeprefix('„Mein Junge hier. ')
 if i==23:t.update(p11s1='«Sa come sono fatti i bambini», disse Mary.',p11s2='«Ne ha dodici.')
 if i==24:
  t['p4s1']=t['p4s1'].replace('sobre ellos','sobre ellas')
  shift('p12s1','—susurró')
  t.update(p2s1='—En realidad no tienen nada malo —dijo—, pero están muy delgadas y débiles.',p2s2='Me tiemblan tanto que me da miedo intentar apoyarme en ellas.')
 if i==25:
  t.update(p9s1='—Eh bien ! Elle ne vous plaît donc pas,',p9s2='madame la corregidora ?')
  t['p9s3']=t['p9s3'].split('l’horloge')[0].strip()
 if i==26:t.update(p7s1='“Yes, Madam...”',p7s2=t['p7s1'].split('” ',1)[1])
 if i==27:
  t['p6s1']=t['p6s1'].split(' Prendemmo')[0]
  t['p6s2']=t['p6s2'].replace('«','“').replace('»','”')+'»'
 if i==28:t['p2s4']='Pues porque usted (¿todavía no quiere entenderlo?), usted, de repente, es decir, con la llegada de su nuevo amigo, se descubrió siendo dos, uno tan distinto del otro que, llegado cierto punto, a la fuerza, sin poder resistir más, tuvo que despedir a uno.'
 if i==31:
  shift('p15s2','exclamó mi tío')
  t['p15s2']=t['p15s2'].rstrip(',')+','

 if i==32:
  shift('p1s2','«Si predica')
  t['p1s3']=t['p1s3'].replace('umore.—«Questo','umore».—«Questo')
 if i==33:t['p2s1']='Dann wirbelte sie rasend um den Tisch des Antipas, wie der Kreisel der Hexen. Und mit einer Stimme, die immer wieder von wollüstigem Schluchzen unterbrochen wurde, sagte er zu ihr: „Komm!'
with ExitStack() as stack:
 for p in [root.parent/'run.lock',*sorted(root.glob('*/.lock'))]:
  fcntl.flock(stack.enter_context(p.open('a')),fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert len(files)==33
 audit=[];operations=[]
 for i,f in enumerate(files+[root/'trois-contes/.book-review.json']):
  if i<33:
   b,n,s,l,pg,x=case(f);d=x['draft'];note=notes[i]
  else:
   b,n,s,l,pg='trois-contes',125,'fr','de',f.parent/'pages/00125';d=read(pg/'de.json');note='Fix|p2s1|Restore the missing dance and simile without adding commas.'
  src=pg/(s+'.json');path=pg/(l+'.json')
  old=lines(d);t=old.copy();edit(i,t)
  assert (old==t)==note.startswith('Keep'),i
  for p in d['paragraphs']:
   for a in p['sentences']:a['target']=t[f"p{p['par_id']+1}s{a['sent_id']+1}"]
  req=r.source_request(r.TranslationResponsePayload.model_validate(read(src)))
  result=r.TranslationResponsePayload.model_validate(d)
  assert list(lines(read(src)))==list(t) and all(w.strip() for w in t.values())
  issues=v.coverage_errors(req,result,s,l)
  issue=build.alignment_issue(req,result)
  if issue or issues:print(i,issue,issues)
  pairs=[p for p in pg.glob('*-*.json') if l in p.stem.split('-')]
  assert len(pairs)==(4 if i==33 else 0) and path.exists()==(i==33)
  out=dest/'staged'/b/pg.name/path.name
  build.save(out,result.model_dump())
  audit.append(dict(id=i,book=b,page=n,source=s,target=l,decision=note,source_hash=digest(src),review_hash=digest(f),result_hash=digest(out),changes={k:[old[k],t[k]] for k in t if t[k]!=old[k]},coverage=issues,alignment=issue))
  operations.append((f,out,path,pairs))
 build.save(dest/'review.json',audit)
 if sys.argv[1:] == ['apply']:
  assert all(not a['coverage'] and not a['alignment'] for a in audit)
  assert all(not read(p) for p in root.glob('*/pending.json'))
  backup=dest/'before'
  backup.mkdir()
  for f,out,path,pairs in operations:
   for p in [f,*pairs,path,path.parents[2]/'.alignment-coverage-review/00125-fr-de.json' if pairs else f]:
    if p.exists():
     q=backup/p.relative_to(root)
     q.parent.mkdir(exist_ok=True,parents=True)
     shutil.copy2(p,q)
     assert digest(q)==digest(p)
  som=root/'sombrero-de-tres-picos'
  assert not (som/'.book-review.json').exists()
  build.save(som/'.book-review.json',dict(signature=read(som/'manifest.json')['signature'],reason='Rebuild from cleaned EPUB before alignment. Editorial line numbers in original prepared source. See outputs/expansion20-audit/recovery.'))
  for a,(f,out,path,pairs) in zip(audit,operations):
   if a['book']==som.name:continue
   assert digest(out)==a['result_hash'] and digest(f)==a['review_hash']
   if pairs:
    for pair in pairs:pair.unlink()
    (path.parents[2]/'.alignment-coverage-review/00125-fr-de.json').unlink()
   build.save(path,read(out))
   assert digest(path)==digest(out)
   f.unlink()
  print('remaining',list(root.glob('*/.translation-review/*.json')))
