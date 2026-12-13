import modal,time,json,gzip,random,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
def request(key,a):
 l,r=key.split('-')
 def sentence(p,s):
    return ''.join(p['words'][i]+p['spaces'][i] for i in p['sentToWordIds'][str(s)]).rstrip()
 x,y=a['src'],a['tgt']
 return dict(src_lang=l,tgt_lang=r,paragraphs=[dict(par_id=k,sentences=[dict(sent_id=s,source=sentence(x,s),target=sentence(y,s)) for s in x['parToSentIds'][str(k)]]) for k in dict.fromkeys(x['parIds'])])
jobs=[]
for f in sorted(Path('.').glob('*.gz')):
 d=json.load(gzip.open(f))
 for k,a in d['alignments'].items():
    if a:jobs.append((f.stem,k,request(k,a)))
random.Random(251).shuffle(jobs)
print(len(jobs))
def run(tag):
 w=modal.Cls.from_name('babeling-align-'+tag+'-t4','AlignService',environment_name='main')()
 with gzip.open(tag+'.jsonl.gz','wt',encoding='utf8') as f:
    warm=set()
    for i,(b,k,req) in enumerate(jobs):
        t=time.perf_counter()
        try:
            data=w.align.remote(req)
        except Exception as e:
            print(b,k,type(e).__name__,str(e)[:160]);raise
        ms=1000*(time.perf_counter()-t)
        assert data.get('reader_model')==('pilot-06-251-v1' if tag.startswith('pilot') else None)
        print(json.dumps([b,k,ms,set(k.split('-'))<=warm,data],ensure_ascii=False),file=f,flush=True)
        warm.update(k.split('-'))
        if i%25==0: print(tag,i,round(ms),time.ctime())
with ThreadPoolExecutor(2) as ex:list(ex.map(run,['student','pilot-06-251']))
