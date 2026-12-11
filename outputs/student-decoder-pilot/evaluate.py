"""Compare fixed and competition-aware rules on the same raw checkpoint scores."""
import json
import random
from pathlib import Path

import numpy as np
from babeling_nlp.align import Aligner
from repair_catalog import CHECKPOINT

out = Path(__file__).resolve().parent
backbone = next(Path.home().glob(".cache/huggingface/hub/models--microsoft--mdeberta-v3-base/snapshots/*/spm.model")).parent
model = Aligner(str(backbone), str(CHECKPOINT))
totals = {}

def masks(grid):
    row = grid.argmax(axis=1)[:, None]
    col = grid.argmax(axis=0)[None, :]
    i,j = np.indices(grid.shape)
    base = grid >= model.reader_threshold
    row_best = grid.max(axis=1)[:, None]
    col_best = grid.max(axis=0)[None, :]
    disputed = ((row_best >= .98) & (col_best >= .98) & (grid < row_best) & (grid < col_best)
                & (abs(row-j) > 2) & (abs(col-i) > 2))
    return {'Shipped':base,'Cutoff 0.90':grid >= .90,
            'Mutual best':base & (grid == row_best) & (grid == col_best),
            'Distant competitors':base & ~disputed}

def evaluate(lang,group,cases):
    for n in range(0,len(cases),6):
        chunk=cases[n:n+6]
        grids=model.binaryalign._student_grids([(a,b) for a,b,_,_,_ in chunk])
        for g,(_,_,sure,possible,cross) in zip(grids,chunk):
            gold=np.zeros(g.shape,bool)
            for i,j in sure: gold[i,j]=True
            possible_only=np.zeros(g.shape,bool)
            for i,j in possible-sure: possible_only[i,j]=True
            multi=gold & ((gold.sum(axis=0)>1)[None,:] | (gold.sum(axis=1)>1)[:,None])
            for rule,keep in masks(g).items():
                counts=totals.setdefault((lang,group,rule),dict.fromkeys(['cases','tp','fp','fn','multi_tp','multi_gold','cross'],0))
                for key,value in zip(counts,[1,(keep&gold).sum(),(keep&~gold&~possible_only).sum(),(gold&~keep).sum(),(keep&multi).sum(),multi.sum(),(keep&cross).sum()]):
                    counts[key]+=int(value)

for lang in ['de','es','it']:
    path=next(Path('../binaryalign/datasets/prepared/test/en-'+lang).glob('*.jsonl'))
    records=random.Random(7301).sample([json.loads(s) for s in path.read_text().splitlines()],48)
    original=[(v['src_words'],v['tgt_words'],set(map(tuple,v['alignment'])),set(map(tuple,v.get('possible_alignment',[]))),False) for v in records]
    evaluate(lang,'Original',original)
    joined=[]
    for k in range(0,len(original),3):
        src,tgt,sure,possible=[],[],set(),set()
        source_slots,target_slots=[],[]
        for z,(a,b,gs,ps,_) in enumerate(original[k:k+3]):
            for dest,links in [(sure,gs),(possible,ps)]:
                dest.update((i+len(src),j+len(tgt)) for i,j in links)
            src.extend(a); tgt.extend(b)
            source_slots.extend([z]*len(a)); target_slots.extend([z]*len(b))
        joined.append((src,tgt,sure,possible,np.not_equal.outer(source_slots,target_slots)))
    evaluate(lang,'Joined triples',joined)
    print(lang,flush=True)
(out/'results.json').write_text(json.dumps([dict(lang=l,group=g,rule=r,**v) for (l,g,r),v in totals.items()],indent=2))

candide={}
for lang in ('en','de'):
    doc=json.loads((out.parent/'candide-page15-pilot'/f'fr-{lang}.json').read_text())
    sid=doc['src']['sentIds'][doc['src']['words'].index('besoins')]
    s,t=[[doc[p]['words'][i] for i in doc[p]['sentToWordIds'][str(sid)]] for p in ['src','tgt']]
    g=model.binaryalign._student_grids([(s,t)])[0]
    relevant_s=['enfants','sanglantes','besoins','naturels']
    relevant_t=(['children','bloody','needs','natural'] if lang=='en' else ['Kinder','blutigen','Bedürfnissen','natürlichen'])
    candide[lang]={rule:[[a,b] for a in relevant_s for b in relevant_t if keep[s.index(a),t.index(b)]] for rule,keep in masks(g).items()}
(out/'candide.json').write_text(json.dumps(candide,indent=2,ensure_ascii=False))
