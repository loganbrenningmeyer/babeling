"""Build a separate page overlay from the verified Pilot candidate."""
from audit import d,load,p,r,edition
from api.services.segmenter import get_segmenter
from api.services.catalog_bucket import read_page,reverse
import expand_catalog as e
from pathlib import Path
import gzip,json,os
from copy import deepcopy
from babeling_nlp.align import Aligner
from binaryalign.inference.reader import READER_ID
from huggingface_hub import snapshot_download
from concurrent.futures import ThreadPoolExecutor
rel='siddhartha/pages/00081.json.gz'
root=Path('siddhartha-repair')
raw=(d/rel).read_bytes()
assert p.digest(raw)==load(d/'siddhartha/manifest.json')['pages']['81']['sha256']
old=json.loads(gzip.decompress(raw));page=deepcopy(old)
original=old['documents']['de']['pages'][0]['src_text']
bad='hatte er es in seinem Herzen gefühlt: "Ein Weg liegt vor dem Hersagen'
assert original.count(bad)==1
texts={
'de':original[original.index('In den Knabenjahren'):original.index('." Da hatte er es')+1].replace(bad,'hatte, wenn er, den Altersgenossen weit voraus, sich mit dem Hersagen'),
'en':'In his boyhood he had tasted it when he had won praise from the Brahmins, when, far ahead of his peers, he had distinguished himself in reciting the sacred verses, in debate with the learned, and as an assistant at the sacrifice.',
'es':'En su niñez lo había saboreado cuando se había ganado los elogios de los brahmanes, cuando, muy por delante de sus compañeros de edad, se había distinguido recitando los versos sagrados, debatiendo con los sabios y ayudando en el sacrificio.',
'fr':'Dans son enfance, il l’avait goûté lorsqu’il avait mérité les éloges des brahmanes, lorsque, bien en avance sur les garçons de son âge, il s’était distingué dans la récitation des vers sacrés, dans les débats avec les savants et comme assistant lors du sacrifice.',
'it':'Nella fanciullezza l’aveva assaporata quando si era meritato le lodi dei brahmani, quando, di gran lunga superiore ai suoi coetanei, si era distinto nella recitazione dei versi sacri, nelle dispute con i sapienti e come assistente al sacrificio.'}
def line(a,i):
 return ''.join(a['words'][j]+a['spaces'][j] for j in a['sentToWordIds'][str(i)]).strip()
def update(a,l):
 assert set(a['parToSentIds'])=={'0'} and a['parToSentIds']['0']==list(range(20))
 result={k:[] for k in ('words','spaces','parIds','sentIds')}
 result.update(sentToWordIds={},sentToParIds={},parToSentIds={'0':list(range(19))})
 for i in range(19):
  if i==4:
   w,s=get_segmenter(l).tokenize_with_spaces(texts[l]);s[-1]+=' '
  else:
   ids=a['sentToWordIds'][str(i+(i>4))]
   w,s=([a[k][j] for j in ids] for k in ('words','spaces'))
  offset=len(result['words']);result['words']+=w;result['spaces']+=s
  result['sentIds']+=[i]*len(w);result['parIds']+=[0]*len(w)
  result['sentToWordIds'][str(i)]=list(range(offset,offset+len(w)));result['sentToParIds'][str(i)]=0
 result['parToWordIds']={'0':list(range(len(result['words'])))}
 assert set(a)==set(result)
 return result
edits={}
for l in texts:
 a=old['alignments']['de-'+('en' if l=='de' else l)]['src' if l=='de' else 'tgt']
 before=line(a,4)+' '+line(a,5)
 doc=page['documents'][l]['pages'][0]
 assert len(doc['blocks'])==1 and doc['src_text']==doc['blocks'][0]['text'] and doc['src_text'].count(before)==1
 edits[l]=[before,texts[l]]
 doc['src_text']=doc['blocks'][0]['text']=doc['src_text'].replace(before,texts[l])
for k,v in page['directions'].items():
 l=k.split('-')[1];a,b=edits[l];assert v['text'].count(a)==1
 v['text']=v['text'].replace(a,b)
for k,a in page['alignments'].items():
 a['src']=update(a['src'],'de');a['tgt']=update(a['tgt'],k[-2:])
model=Aligner(model_name=snapshot_download(r.MODEL_NAME,local_files_only=True),ckpt_path=str(r.CHECKPOINT))
assert READER_ID==p.MODEL and model.binaryalign.reader is not None
def score(pairs):
 return READER_ID,[(a,b) for a,b,_ in model.binaryalign._page_links(pairs,model.reader_threshold,False)]
# Score only the restored sentence. Reindex existing groups elsewhere.
def local(a,i):
 u,v,pair=list(p.sentences(a))[i]
 pos={x:j for j,x in enumerate(v)}
 return pair,{j:[pos[t] for t in a['align']['srcToTgt'][str(x)]] for j,x in enumerate(u) if str(x) in a['align']['srcToTgt']}
fresh=score([list(p.sentences(a))[4][2] for a in page['alignments'].values()])[1]
def combined(pairs):
 links=[]
 for (k,a),result in zip(page['alignments'].items(),fresh,strict=True):
  for i in range(19):
   if i==4:links.append(result);continue
   pair,f=local(old['alignments'][k],i+(i>4))
   assert pairs[len(links)]==pair
   g={}
   for j,ts in f.items():
    for t in ts:g.setdefault(t,[]).append(j)
   links.append((f,g))
 return READER_ID,links
blob=p.rebuild(page,combined)
def verify(l):
 a=read_page(blob,'siddhartha',81,'de',l);b=read_page(blob,'siddhartha',81,l,'de')
 assert reverse(a['alignment'])==b['alignment']
 for left,right in [(a,b),(b,a)]:
  assert r.compact(left['reference'])==r.compact(right['document']['pages'][0]['src_text'])
  assert r.compact(left['reference'])==r.compact(''.join(left['alignment']['tgt']['words']))
 al=a['alignment'];ed={'de':edition(al['src']),l:edition(al['tgt'])}
 req=r.pair_request(ed,('de',l));aligned=r.AlignResponse.model_validate(al)
 e.check_alignment(req,aligned,l)
 assert not r.alignment_findings(aligned,req)
 assert local(al,4)[1]
 source=r.source_request(ed['de'])
 assert not r.alignment_issue(source,ed[l])
 nxt=json.load(gzip.open(d/'siddhartha/pages/00082.json.gz'))
 errors=r.acceptance_errors(source,ed[l],'de',l,line(nxt['alignments']['de-'+l]['src'],0))
 print(l,errors,flush=True)
 return errors
with ThreadPoolExecutor(4) as pool:results=dict(zip(['en','es','fr','it'],pool.map(verify,['en','es','fr','it'])))
p.save(root/rel,blob)
p.save(root/'receipt.json',p.encode(dict(base=p.digest(raw),sha256=p.digest(blob),path=rel,model=READER_ID,edits=edits,results=results)))
print('checked',flush=True)
os._exit(0)
