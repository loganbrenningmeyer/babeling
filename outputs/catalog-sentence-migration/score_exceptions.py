"""Score only the sentences newly flagged for sparse coverage on the merged page."""
import gzip,json
from collections import defaultdict
from pathlib import Path
from build import OUT,BASE,read,pane,dump
from babeling_nlp.align import Aligner
from repair_catalog import CHECKPOINT
import numpy as np

backbone=next(Path.home().glob('.cache/huggingface/hub/models--microsoft--mdeberta-v3-base/snapshots/*/spm.model')).parent
model=Aligner(str(backbone),str(CHECKPOINT))
todo=defaultdict(list)
for v in read(OUT/'triage.json'):
    if v['kind']=='new_sparse':todo[v['book']].append(v)
results=[]
for b in read(BASE/'release-selection.json'):
    slug,src=b['id'],b['source']
    if slug not in todo:continue
    with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as inp:
        records={r['page']:r for line in inp if (r:=json.loads(line))['page'] in {v['page'] for v in todo[slug]}}
    for v in todo[slug]:
        n,t=v['page'],v['target']
        r=records[n];mapping=[]
        for p in r['groups']:
            for g in p:mapping.extend([(mapping[-1]+1) if mapping else 0]*len(g))
        a=read(Path(b['bundle'])/'pages'/f'{n:05}'/f'{src}-{t}.json')
        left,right=[pane(a[k],mapping) for k in ('src','tgt')]
        affected=set((side,i) for side,i in v['tokens'])
        for sid in sorted({(left if side=='src' else right)['sentIds'][i] for side,i in affected}):
            si,ti=[p['sentToWordIds'][str(sid)] for p in (left,right)]
            sw,tw=[[p['words'][i] for i in idx] for p,idx in ((left,si),(right,ti))]
            f,rev=model.binaryalign._student_grids([(sw,tw),(tw,sw)])
            added=[]
            for x,y in zip(*np.nonzero((f>=model.reader_threshold)|(rev.T>=model.reader_threshold))):
                i,j=si[x],ti[y]
                if ('src',i) not in affected and ('tgt',j) not in affected:continue
                if j in a['align']['srcToTgt'].get(str(i),[]):continue
                added.append([i,j,sw[x],tw[y],round(float(f[x,y]),3),round(float(rev[y,x]),3)])
            results.append(dict(book=slug,page=n,src=src,tgt=t,sid=sid,source=' '.join(sw),target=' '.join(tw),proposals=added,
                                source_tokens=list(zip(si,sw)),target_tokens=list(zip(ti,tw)),sparse=v['tokens']))
(OUT/'exception-scores.json').write_text(dump(results))
for i,r in enumerate(results):
    print(i,r['book'],r['page'],r['src'],r['tgt'],r['source'],'//',r['target'],'\n',r['proposals'])
