import json,gzip,numpy as np,matplotlib.pyplot as plt
from collections import Counter
from pathlib import Path
logs=[[json.loads(s) for s in gzip.open(t+'.jsonl.gz')] for t in ('student','pilot-06-251')]
assert [(r[0],r[1],r[3]) for r in logs[0]]==[(r[0],r[1],r[3]) for r in logs[1]]
warm=np.array([[r[2] for r in log if r[3]] for log in logs])
print(Counter(r[1] for r in logs[1]),warm.shape)
print('first', [l[0][2] for l in logs], 'warm',np.percentile(warm,[50,95,99],axis=1),'mean',warm.mean(1))
print('bucket',np.percentile([int(s.split()[2]) for s in open('read.log')],[50,95]))
print('delta CI',np.percentile(np.random.default_rng(2).choice(warm[1]-warm[0],size=(5000,warm.shape[1])).mean(1),[2.5,97.5]))
fig,ax=plt.subplots(figsize=(9,3.25));fig.subplots_adjust(0,0,1,1)
ax.set(xlim=(0,900),ylim=(0,325));ax.axis('off')
def t(x,y,s,sz=11,b=False,c='#17364a'):ax.text(x,y,s,fontsize=sz,color=c,weight='bold' if b else 'normal',va='center')
t(25,296,'Live Modal T4   /   Round-trip latency',17,True)
t(25,260,f'50 books  ·  200 paired page requests  ·  {warm.shape[1]} warm per model  ·  Lower is better')
t(25,225,'■  Student',11,True,'#26516c');t(150,225,'■  Pilot 06 · 251',11,True,'#107c71')
vals=np.array([np.median(warm,1),np.percentile(warm,95,axis=1)])
for i,key in enumerate(['Warm median','Warm p95','First request']):
 y=181-i*61;t(25,y,key,11,True)
 for j,c in enumerate(['#26516c','#107c71']):
    v=vals[i,j] if i<2 else logs[j][0][2]/1000
    width=v*520/(vals.max() if i<2 else max(l[0][2]/1000 for l in logs))
    ax.barh(y+11-22*j,width,17,left=165,color=c)
    t(175+width,y+11-22*j,f'{v:.0f} ms' if i<2 else f'{v:.1f} s',10,True,c)
t(25,15,'One sequential stream per model. First requests include startup and use a separate seconds scale.',10)
root=Path('../../../../binaryalign/figures')
fig.savefig(root/'pilot-251-modal.png',dpi=220);fig.savefig(root/'pilot-251-modal-preview.png',dpi=105)
