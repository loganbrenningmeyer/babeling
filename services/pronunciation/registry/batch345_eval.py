"""Paired timing proxies on the same masters. Never updates production."""
import json
import sys
from multiprocessing import get_context
from pathlib import Path
import numpy as np
import soundfile as sf
from mfa_snapshot import OUT,review
from mfa_words import group
from acoustic_edges import measure,locate,level
from acoustic_report import check

ROOT=OUT.parents[1]/'batch345'
SIZES=['150','600','600-repeat','1200','2400','4800']
items=json.loads((ROOT/'items.json').read_bytes())

def score(pair):
    h,intervals=pair
    v,text,phrases=items[h]
    try:
        marks=group(text,intervals)
    except ValueError as e:
        return h,dict(error=str(e),passed=False)
    x,sr=sf.read(OUT/'input'/'deDE'/v/(h+'.flac'))
    assert sr==24000
    energy=np.mean(x[:len(x)//120*120].reshape(-1,120)**2,axis=1)
    onsets=[j/200 for i,j in level.runs(energy<10**-4.5) if j-i>=30 and j>=200 and np.count_nonzero(energy[j:j+18]>1e-4)>=8]
    starts=np.array([a for a,b,p in marks])
    gaps=[int(round(1000*min(abs(starts[1:]-t)))) for t in onsets]
    edges={i for s in phrases for i in (locate(text,s) or [])}
    data=measure(x,marks,edges)
    decisions=[check(dict(state='accepted',attempt=0,unit=1,lang='de',text=text),dict(marks=marks),data,dict(receipt_hold=False,unit=1,location=[0,0,'de'],text=s)) for s in phrases]
    passed=all(d['action']=='listen' for d in decisions)
    return h,dict(starts=np.rint(1000*starts).astype(int).tolist(),onsets=gaps,passed=passed,decisions=decisions)

def run(size):
    words=json.loads((ROOT/size/'words.json').read_bytes())
    n=min(600,int(size.split('-')[0]))
    with get_context('spawn').Pool(5) as pool:
        result=dict(pool.map(score,[(h,words.get(h,[])) for h in list(items)[:n]],chunksize=4))
    (ROOT/size/'scores.json').write_text(json.dumps(result))

def summarize():
    results={s:json.loads((ROOT/s/'scores.json').read_bytes()) for s in SIZES if (ROOT/s/'scores.json').exists()}
    if '600' not in results:return
    for n in [150,600]:
        pool={k:v for k,v in results.items() if len(v)>=n}
        common=[h for h in list(items)[:n] if all('starts' in data[h] for data in pool.values())]
        print('common',n,len(common))
        for size,data in pool.items():
            stats=json.loads((ROOT/size/'report.json').read_bytes())
            stats.update(speed=stats['audio']/stats['elapsed'],rate=stats['elapsed']/stats['size'])
            gaps=[g for h in common for g in data[h]['onsets']]
            base=results['600']
            delta=np.array([abs(t-u) for h in common for t,u in zip(data[h]['starts'],base[h]['starts'],strict=True)])
            diffs=[int(data[h]['passed'])-int(base[h]['passed']) for h in list(items)[:n]]
            stats.update(passed=sum(data[h]['passed'] for h in list(items)[:n]),gained=diffs.count(1),lost=diffs.count(-1),gaps=len(gaps),p50=np.median(gaps),p90=np.percentile(gaps,90),within80=sum(g<=80 for g in gaps),starts=len(delta),changed=int(sum(delta!=0)),over50=int(sum(delta>50)))
            print(size,' '.join(f'{k}={v:.3f}' if isinstance(v,float) else f'{k}={v}' for k,v in stats.items()))
            (ROOT/size/f'summary{n}.json').write_text(json.dumps(stats))
if __name__=='__main__':
    if len(sys.argv)>1:run(sys.argv[1])
    else:summarize()
