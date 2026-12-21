"""Summarize standard Luna pilot files using returned usage and the focused inventory."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sqlite3
import sys

import matplotlib.pyplot as plt
import numpy as np

root, out = map(Path,sys.argv[1:])
out.mkdir(exist_ok=True,parents=True)
db = sqlite3.connect((root/'pilot.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
usage = defaultdict(Counter)
rows = []
for stage in ['draft','review']:
    for line in (root/stage/'map.jsonl').read_text().splitlines():
        key, lang, target, verify, ids = json.loads(line)
        inp, output = db.execute('select input_tokens,output_tokens from receipt where request=?',(key,)).fetchone()
        pair=usage[lang,target]
        pair.update({stage:len(ids),'input':inp,'output':output})
        if not verify:
            for uid in ids:
                word,pos,ref,evidence,gloss,verdict = db.execute('''select spelling,pos,ref,s.gloss,d.gloss,verdict
                    from seed s join draft d using(id) where id=? and target=?''',(uid,target)).fetchone()
                if verdict.startswith("held:"): verdict="held"
                assert verdict in ('accepted','rejected','invalid','held')
                pair[verdict]+=1
                rows.append([uid,lang,target,word,pos,ref,evidence,gloss,verdict])
with (out/'audit.csv').open('w') as f:
    writer=csv.writer(f)
    writer.writerow('id language target word pos evidence_language sense gloss verdict'.split())
    writer.writerows(rows)
langs='en fr de es it ar ko'.split()
matrix=np.full((7,7),np.nan)
total=Counter()
with (out/'usage.csv').open('w') as f:
    writer=csv.writer(f)
    fields='draft review accepted rejected held invalid input output slots usd projected_usd'.split()
    writer.writerow(['language','target',*fields])
    for (l,t),c in sorted(usage.items()):
        assert c['review']==c['accepted']+c['rejected']+c['held']
        c['slots']=db.execute('select count(*) from seed where lang=? and (pud>0 or books>=2) and uncommon=0 and instr(targets,?)>0',(l,t)).fetchone()[0]
        c['usd']=(c['input']*0.10+c['output']*0.50)/1e6
        c['projected_usd']=c['usd']*c['slots']/c['draft']
        matrix[langs.index(l),langs.index(t)]=100*c['accepted']/c['draft']
        total.update(c)
        writer.writerow([l,t,*[c[k] for k in fields]])
print(total)
(out/'summary.json').write_text(json.dumps(total,indent=2))
fig,ax=plt.subplots(figsize=(9,6))
fig.subplots_adjust(left=.12,right=.96,bottom=.20,top=.76)
ax.imshow(matrix,aspect='auto',vmin=0,vmax=100,cmap="YlGnBu")
ax.set_xticks(range(7),[x.upper() for x in langs])
ax.set_yticks(range(7),[x.upper() for x in langs])
ax.xaxis.tick_top()
ax.tick_params(length=0,pad=8)
ax.spines[:].set_visible(False)
for (l,t),c in usage.items():
    i,j=langs.index(l),langs.index(t)
    ax.text(j,i,f"{c['accepted']}/{c['draft']}",ha='center',va='center',color='white' if matrix[i,j]>55 else '#16354c',weight='bold')
for i in range(7):
    ax.axhline(i+.5,color='white',lw=3)
    ax.axvline(i+.5,color='white',lw=3)
fig.text(.04,.91,'Live dictionary pilot   /   Luna review',weight='bold',size=18,color='#153147')
fig.text(.04,.845,'Rows: reading language    •    Columns: definition language    •    Darker cells: higher acceptance',size=11)
fig.text(.04,.112,f"{total['accepted']:,} accepted / {total['draft']:,} requested    •    {total['rejected']} rejected    •    {total['held']} held    •    {total['invalid']} empty or invalid",weight='bold',size=12)
fig.text(.04,.054,'Each cell shows accepted / requested. Automated acceptance does not establish translation accuracy.',size=10)
fig.savefig(out/'acceptance.png',dpi=160)
