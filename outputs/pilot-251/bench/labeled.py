import json,modal,itertools,collections
from pathlib import Path
import sys
base=Path('../../../../binaryalign/runs/reader-251')
rows=list(map(json.loads,open(base/'predictions.jsonl',encoding='utf8')))
groups=collections.defaultdict(list)
for i,t in enumerate(rows):
 for j in [0,1]:
    l,r=t['langs'][::1-2*j]
    groups[l,r].append((i,j))
worker=modal.Cls.from_name('babeling-align-pilot-06-251-t4','AlignService',environment_name='main')()
with open('labeled.jsonl','w',encoding='utf8') as out:
 for (l,r),ids in groups.items():
    for start in range(0,len(ids),12):
        batch=ids[start:start+12]
        def text(h):return ''.join(w+s for _,w,s in h).rstrip()
        payload=dict(src_lang=l,tgt_lang=r,paragraphs=[dict(par_id=0,sentences=[dict(sent_id=k,source=text(rows[i]['tokens'][j]),target=text(rows[i]['tokens'][1-j])) for k,(i,j) in enumerate(batch)])])
        res=worker.align.remote(payload)
        assert res['reader_model']=='pilot-06-251-v1'
        for k,(i,j) in enumerate(batch):
            maps=[];valid=True
            for h,pane,key in [(j,'src','src_to_tgt'),(1-j,'tgt','tgt_to_src')]:
                pos=res[pane]['sent_to_word_ids'][k]
                target=res['tgt' if pane=='src' else 'src']['sent_to_word_ids'][k]
                valid &= [res[pane]['words'][u] for u in pos]==[w for _,w,_ in rows[i]['tokens'][h]]
                maps.append({str(n):[target.index(v) for v in res['align'][key][idx]] for n,idx in enumerate(pos) if idx in res['align'][key]})
            maps=maps[::1-2*j]
            print(json.dumps([i,j,valid,maps==rows[i]['pred'][j]['pilot'],maps]),file=out,flush=True)
