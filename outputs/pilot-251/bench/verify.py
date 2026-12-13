import json,gzip,numpy as np,collections
from pathlib import Path
from api.schemas.align import ModelAlignment
from api.services.catalog_bucket import read_page,pack_page,reverse
from api.services.aligner import reader_alignment
from api.schemas.align import AlignRequest
out={}
for tag in ['student','pilot-06-251']:
 rows=[json.loads(s) for s in gzip.open(tag+'.jsonl.gz')]
 print(tag,len(rows),'cold',rows[0][2],'warm',np.percentile([r[2] for r in rows if r[3]],[50,95,99]))
 assert len(rows)==200
 counts=collections.Counter()
 for b,k,ms,w,d in rows:
    page=json.load(gzip.open(b+'.gz'))
    orig=page['alignments'][k]
    l,r=k.split('-')
    model=ModelAlignment.model_validate(d)
    if tag=='student':
        res=model.model_dump(mode='json',by_alias=True)
    else:
        res=reader_alignment(AlignRequest(src_lang=l,tgt_lang=r,paragraphs=[]),model).model_dump(mode='json',by_alias=True)
        assert res['readerAlignmentVersion']==5
    diff={name for h in ['src','tgt'] for name in orig[h] if orig[h][name]!=res[h][name]}
    counts[tuple(sorted(diff))]+=1
    if diff-{'spaces'}:print(b,k,diff)
    if tag=='student':continue
    if diff-{'spaces'} and __import__('os').getenv('FALLBACK'):
        from fallback import run
        res=run(orig);diff=set()
    x,y=res['align']['srcToTgt'],res['align']['tgtToSrc']
    for h,o,fw,bw in [('src','tgt',x,y),('tgt','src',y,x)]:
        for i,js in fw.items():
            for j in js:
                assert res[h]['sentIds'][int(i)]==res[o]['sentIds'][j]
                assert int(i) in bw[str(j)] and all(fw[str(z)]==js for z in bw[str(j)])
    if not diff-{'spaces'}:
        out.setdefault(b,{})[k]={**orig,'align':res['align'],'readerAlignmentVersion':5}
 print(counts)
sizes=[]
for b,changes in out.items():
 blob=Path(b+'.gz').read_bytes();page=json.loads(gzip.decompress(blob))
 if changes.keys()!=page['alignments'].keys():continue
 resp={}
 n=next(iter(page['documents'].values()))['pages'][0]['page_number']
 for k,d in page['directions'].items():
    a,z=k.split('-')
    obj=read_page(blob,b,n,a,z)
    obj['alignment']=changes[k] if k in changes else reverse(changes[z+'-'+a])
    resp[a,z]=obj
 newer=pack_page(b,n,resp)
 for pair,obj in resp.items():assert read_page(newer,b,n,*pair)==obj
 sizes.append([len(blob),len(newer)])
print('roundtrips',len(sizes),np.sum(sizes,0))
