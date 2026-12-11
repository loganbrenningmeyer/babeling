from collections import Counter
import hashlib
import gzip,json
from pathlib import Path
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parent
rows=json.loads((root/'decisions.json').read_bytes())
events=json.loads((root/'events.json').read_bytes())
kinds={'fr_title':'French honorific','it_title':'Italian title','fr_attribution':'French speech attribution','es_turn':'Spanish, before ¡','es_after':'Spanish, after !','fr_turn':'French » « speaker change','it_turn':'Italian » « speaker change'}
fixed={'join','split'}
groups=[]
for k,label in kinds.items():
    subset=[r for r in rows if r['kind']==k]
    groups.append((label,sum(e['kind']==k for e in events),len(subset),sum(r['decision'] in fixed for r in subset)))
patch=root/'supplement.jsonl.gz'
with gzip.open(patch,'rt') as f:
    records=[(r['book'],r['page']) for line in f if (r:=json.loads(line))]
assert len(records)==len(set(records))==len({(r['book'],r['page']) for r in rows if r['decision'] in fixed})
summary=dict(parent_manifest_sha256=hashlib.sha256((root.parent/'catalog-sentence-migration/candidate/manifest.json').read_bytes()).hexdigest(),supplement_sha256=hashlib.sha256(patch.read_bytes()).hexdigest(),patched_pages=len(records),directional_database_checks=len(records)*8,applicable_source_pages=7589,total_catalog_pages=12955,flagged_pages=len({(r['book'],r['page']) for r in rows}),decisions=Counter(r['decision'] for r in rows),groups=[dict(pattern=l,matches=m,baseline=b,repaired=f,remaining=b-f) for l,m,b,f in groups])
(root/'manifest.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
print(json.dumps(summary,indent=2,ensure_ascii=False))
fig,ax=plt.subplots(figsize=(9.4,4.2))
fig.subplots_adjust(left=.28,right=.85,top=.80,bottom=.18)
for i,(label,m,b,f) in enumerate(groups):
    ax.barh(i,f,color='#19776e',height=.54)
    ax.barh(i,b-f,left=f,color='#e1a343',height=.54)
    ax.text(b+3,i,f'{f} / {b}',va='center',fontsize=10)
ax.invert_yaxis()
ax.set_yticks(range(len(groups)),[r[0] for r in groups])
ax.set_xlim(0,300)
ax.set_xlabel('Flagged source boundaries in the staged catalog')
ax.spines[['right','top','left']].set_visible(False)
ax.tick_params(axis='y',length=0)
ax.set_axisbelow(True)
ax.grid(axis='x',alpha=.16)
fig.text(.04,.93,'Which catalog boundaries can be repaired automatically?',fontsize=16,weight='bold')
fig.text(.04,.86,'Teal = repaired     •     Amber = deferred     •     Labels show repaired / flagged before the sweep',fontsize=10)
fig.savefig(root/'boundary-sweep.png',dpi=155,facecolor='white')
