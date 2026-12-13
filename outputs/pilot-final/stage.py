from verdict import *
import catalog_pilot as p,repair_catalog as r,expand_catalog as e
from api.services.segmenter import get_segmenter
from api.services.catalog_bucket import read_page,reverse
from audit import edition
from copy import deepcopy
import re
from huggingface_hub import snapshot_download
from babeling_nlp.align import Aligner
root=Path('repairs');root.mkdir(exist_ok=True)
patches={}
def change(b,n,k,i,values):
 rows=sentences(b,n,k)
 patches[b,int(n),k]=dict(zip(range(i,i+len(values)),values))
def edit(idx,i,fn):
 b,n,k=key(idx);old=[z for a,z in sentences(b,n,k)]
 change(b,n,k,i,fn(old,i))
def cut(t,i,marker):
 a,b=t[i+1].split(marker,1)
 return [t[i]+' '+a.rstrip(),marker+b]
edit(4,9,lambda t,i:cut(t,i,'¡Ojalá'))
edit(1351,18,lambda t,i:['—¿No vendrás?'])
edit(3362,0,lambda t,i:[t[0].split(' Ich glaube, dass die Welt dann')[0]])
edit(667,9,lambda t,i:[t[i].replace('—and è',' — ed è').replace('vedo—disse','vedo — disse')])
edit(1229,8,lambda t,i:[t[i].replace('greet you, Erich','greet you, [Footnote: This greeting is especially common in southern Germany.] Erich')])
edit(333,40,lambda t,i:['Dein anderer Freund, der Mond, ist da und kommt dich besuchen!'])
edit(482,0,lambda t,i:[t[i].replace('Il est','Elle est').replace('s’il ne','si elle ne').replace('qu’il n’en','qu’elle n’en')])
edit(1480,25,lambda t,i:[t[i]+'»'])
edit(1841,9,lambda t,i:['Klipp!','Klapp!'])
edit(2377,11,lambda t,i:['—'+t[i]])
edit(2417,14,lambda t,i:[t[i].removesuffix('“')])
edit(3308,3,lambda t,i:[t[i].removeprefix('“')])
edit(1362,4,lambda t,i:[t[i].replace('erst heute Nachmittag aus','aus').replace(' nach Hause gekommen“','“').replace(') „.',') „erst heute Nachmittag nach Hause gekommen.')])
edit(2234,12,lambda t,i:['Der arme junge Mann!', 'Was für ein Unglück!“ '+t[i+1]])
edit(2653,1,lambda t,i:[t[i].split(' Traduire :')[0], 'Traduire :'+t[i].split(' Traduire :')[1]+' '+t[i+1]])
edit(2668,11,lambda t,i:['«Ma non è soltanto questa vicenda», continuò, «a fondare la mia antipatia.', t[i+1].split('antipatia. ')[1]])
change('i-promessi-sposi',410,'it-es',11,cut([z for a,z in sentences('i-promessi-sposi',410,'it-es')],11,'Usted volverá'))
change('i-promessi-sposi',150,'it-es',11,cut([z for a,z in sentences('i-promessi-sposi',150,'it-es')],11,'nunca deja'))
change('fuente-ovejuna',60,'es-it',19,['ché agli uomini di rango','nessuno frena i piaceri;','là i mariti si vantano','che si faccia visita alle loro mogli.'])
change('fuente-ovejuna',95,'es-it',10,['perda la pazienza con voi','un uomo che, in fondo, ama;','perché se voi pretendete'])
edit(179,9,lambda t,i:[t[i].replace('Türke; ich','Türke, „ich')])
edit(213,6,lambda t,i:['Eran más de las dos cuando se acostó.'])
edit(1782,0,lambda t,i:[t[0].removesuffix('”')])
patches['alice-in-wonderland',26,'en-es'][6]='«'+sentences('alice-in-wonderland',26,'en-es')[6][1]
edit(400,15,lambda t,i:['Es sind die Worte,','die ich sage, die sie zwischen den blauen Zweigen erzittern lassen!', 'Denn Ihr zittert wie ein Blatt unter den Blättern!'])
def compact(s):return ''.join(s.split())
def replace(blocks,old,new,offset):
 hits=[]
 for block in blocks:
  s=block['text'] or ''
  pos=offset
  offset-=len(compact(s))
  if pos<0 or offset>=0:continue
  indexes=[j for j,ch in enumerate(s) if not ch.isspace()]
  assert compact(s)[pos:].startswith(compact(old)) and not (block['display'] or {}).get('runs')
  hits.append((block,s,indexes[pos],indexes[pos+len(compact(old))-1]+1))
 assert len(hits)==1,(old[:60],len(hits))
 block,s,l,h=hits[0];block['text']=s[:l]+new+s[h:]
def prepare(b,n,k,changes):
 rel=f'{b}/pages/{n:05}.json.gz';data=(d/rel).read_bytes()
 assert p.digest(data)==json.load(open(d/b/'manifest.json'))['pages'][str(n)]['sha256']
 page=json.loads(gzip.decompress(data));x,y=k.split('-');back=y+'-'+x
 pair=k if k in page['alignments'] else back
 a=page['alignments'][pair];target=a['tgt' if pair==k else 'src']
 doc=page['documents'][y]['pages'][0];blocks=doc['blocks'];before=doc['src_text']
 old=[z for _,z in sentences(b,n,k)]
 assert all(old[i]!=v for i,v in changes.items())
 if compact(''.join(old[i] for i in changes))!=compact(''.join(changes.values())):
  for i in sorted(changes,reverse=True):
   if b=='alice-in-wonderland' and i in (9,10):continue
   replace(blocks,old[i],changes[i],len(compact("".join(old[:i]))))
  after='\n\n'.join(bl['text'] for bl in blocks if bl['text'])
  assert compact(after)==compact(''.join(changes.get(i,z) for i,z in enumerate(old)))
  doc['src_text']=after;page['directions'][k]['text']=after
 arr=deepcopy(target)
 for field in ('words','spaces','sentIds','parIds'):arr[field]=[]
 arr['parToWordIds']={};arr['sentToWordIds']={}
 for i,t in enumerate(old):
  ids=target['sentToWordIds'][str(i)];pid=target['sentToParIds'][str(i)]
  if i in changes:
   w,sp=get_segmenter(y).tokenize_with_spaces(changes[i])
   sp[-1]+=target['spaces'][ids[-1]]
  else:w,sp=([target[f][j] for j in ids] for f in ('words','spaces'))
  ix=list(range(len(arr['words']),len(arr['words'])+len(w)))
  arr['sentToWordIds'][str(i)]=ix;arr['parToWordIds'].setdefault(str(pid),[]).extend(ix)
  arr['words']+=w;arr['spaces']+=sp;arr['parIds']+=[pid]*len(w);arr['sentIds']+=[i]*len(w)
 assert compact(''.join(arr['words']))==compact(doc['src_text'])
 target.update(arr)
 return page,pair,rel,[(i,old[i],v) for i,v in changes.items()]
if __name__=='__main__':
 tasks=[]
 for (b,n,k),changes in patches.items():
  try:tasks.append((b,n,k,*prepare(b,n,k,changes)))
  except Exception as err:print(b,n,repr(err));raise
 print('Prepared',len(tasks))
 model=Aligner(model_name=snapshot_download(r.MODEL_NAME,local_files_only=True),ckpt_path=str(r.CHECKPOINT))
 from binaryalign.inference.reader import READER_ID
 assert model.binaryalign.reader is not None and READER_ID==p.MODEL
 def batch(pairs):
  return READER_ID,[(a,b) for a,b,_ in model.binaryalign._page_links(pairs,model.reader_threshold,False)]
 receipts=[]
 for b,n,k,page,pair,rel,edits in tasks:
  a=page['alignments'][pair]
  if b not in ('alice-in-wonderland','cyrano-de-bergerac') and (root/rel).exists():
   cached=json.loads(gzip.decompress((root/rel).read_bytes()))
   a['align']=cached['alignments'][pair]['align']
   assert cached==page
  else:p.rebuild({'alignments':{pair:a}},batch)
  blob=gzip.compress(p.encode(page),mtime=0)
  x,y=k.split('-');back=y+'-'+x
  fwd=read_page(blob,b,n,x,y);rev=read_page(blob,b,n,y,x)
  assert fwd['alignment']==reverse(rev['alignment'])
  for response,z in [(fwd,rev),(rev,fwd)]:
   assert compact(response['reference'])==compact(z['document']['pages'][0]['src_text'])
  q=fwd['alignment'];ed={x:edition(q['src']),y:edition(q['tgt'])}
  req=r.pair_request(ed,(x,y));al=r.AlignResponse.model_validate(q)
  e.check_alignment(req,al,rel)
  assert not r.alignment_issue(r.source_request(ed[x]),ed[y])
  gaps=[v.sentence for v in r.alignment_findings(al,req)]
  print(b,n,k,gaps)
  p.save(root/rel,blob)
  receipts.append(dict(book=b,page=n,pair=k,edits=edits,path=rel,base=p.digest((d/rel).read_bytes()),sha256=p.digest(blob),gaps=gaps))
 p.save(root/'overlay.json',p.encode(receipts))
 print('validated',len(receipts),flush=True)
 os._exit(0)
