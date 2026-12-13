import os,json,gzip,sys,traceback,multiprocessing as mp
from pathlib import Path
from collections import Counter
import repair_catalog as r,catalog_pilot as p
from api.services.catalog_bucket import reverse
d=Path(os.environ['D']);o=Path(__file__).parent
load=lambda path:json.loads(path.read_bytes())
pins=load(d/'source.json');new=load(d/'releases.json')
assert pins==load(p.ROOT/'releases.json') and set(pins)==set(new) and len(new)==50
prefix='candidates/'+p.MODEL+'/'+p.digest(p.encode(pins))[:16]+'/reader/'
def check(e,path):
 data=(d/path).read_bytes()
 assert e==dict(e,bytes=len(data),sha256=p.digest(data),key=prefix+path)
 return data
def edition(a):
 def text(s):return ''.join(a['words'][i]+a['spaces'][i] for i in a['sentToWordIds'][str(s)]).strip()
 return r.TranslationResponsePayload(paragraphs=[dict(par_id=int(k),sentences=[dict(sent_id=i,target=text(s)) for i,s in enumerate(a['parToSentIds'][k])]) for k in sorted(a['parToSentIds'],key=int)])
def book(b):
 c=Counter();n=0;k=''
 with (o/(b+'.jsonl')).open('w') as f:
  def flag(reason,*more):
   c[reason]+=1;print(json.dumps([b,n,k,reason,*more],ensure_ascii=False,default=str),file=f)
  try:
   rel=b+'/manifest.json';old=json.loads(p.read(pins[b],rel));m=json.loads(check(new[b],rel))
   assert old==dict(m,pages=old['pages']) and old['pages'].keys()==m['pages'].keys()
   for n,e in m['pages'].items():
    rel=f'{b}/pages/{int(n):05}.json.gz';base=old['pages'][n]
    raw=p.read(base,rel);page=json.loads(gzip.decompress(raw))
    c['pages']+=1
    if not any(page['alignments'].values()):
     assert e==base;c['images']+=1;continue
    blob=check(e,rel)
    assert load((d/rel).with_suffix('.receipt'))==[p.MODEL,base['sha256'],e['sha256']]
    p.verify(page,blob,b,int(n),False)
    docs=page['documents'];src=next(iter(docs.values()))['original_lang']
    assert len(docs)==5 and len(page['directions'])==8
    panes={}
    for k,v in page['directions'].items():
     x,y=k.split('-');a=reverse(page['alignments'][y+'-'+x]) if v['reverse'] else page['alignments'][k]
     if v['text']!=docs[y]['pages'][0]['src_text']:
      if r.compact(v['text'])!=r.compact(docs[y]['pages'][0]['src_text']):flag('reference')
      else:c['spacing']+=1
     assert a and a['readerAlignmentVersion']==5
     assert panes.setdefault(x,a['src'])==a['src'] and panes.setdefault(y,a['tgt'])==a['tgt']
     if r.compact(''.join(a['src']['words']))!=r.compact(docs[x]['pages'][0]['src_text']):flag('words')
     c['directions']+=1
     if x!=src:continue
     list(p.sentences(a))
     ed={x:edition(a['src']),y:edition(a['tgt'])};req=r.source_request(ed[x]);t=ed[y]
     ar=r.pair_request(ed,(x,y));al=r.AlignResponse.model_validate(a)
     for issue in r.alignment_findings(al,ar):
      i=issue.sentence
      if i is None:flag(issue.reason);continue
      s=[s for par in ar.paragraphs for s in par.sentences][i];flag(issue.reason,i,s.source,s.target)
     for pid,why in r.coverage_errors(req,t,x,y).items():flag('coverage',pid,why,ar.paragraphs[pid].model_dump())
     if z:=r.alignment_issue(req,t):flag('slot',z)
     for left,right in r.duplicate_pairs(req,t):flag('dup',*[ar.paragraphs[i].sentences[j].model_dump() for i,j in (left,right)])
     for pid,q in r.quote_candidates(req,t,x,y).items():flag('quote',pid,q,ar.paragraphs[pid].model_dump())
     for pid in r.overlap_candidates(req,t):flag('overlap',pid,ar.paragraphs[pid].model_dump())
     for pid in r.context_candidates(req,t,x,y):flag('context',pid,ar.paragraphs[pid].model_dump())
     c['pairs']+=1
   c['done']=1
   (o/(b+'.counts')).write_text(json.dumps(c))
  except Exception:flag('error',traceback.format_exc())
 print(b,c,flush=True)
if __name__=='__main__':
 with mp.get_context('fork').Pool(5) as pool:pool.map(book,sorted(pins),chunksize=1)
