import json
from pathlib import Path
import matplotlib.pyplot as plt
p=Path(__file__).parent
r=json.loads((p/'pilot.json').read_text())
fig=plt.figure(figsize=(10,3.6))
ink='#152943'
def t(x,y,s,size=11,c=ink,b=False,ha='left'):fig.text(x,y,s,fontsize=size,color=c,weight='bold' if b else 'normal',ha=ha,va='center')
t(.035,.91,'French forms that reach a stored definition',17,b=True)
t(.035,.805,'134,103 word occurrences across 500 catalog pages  ·  Same rebuilt definitions in all three tests',10)
t(.035,.67,'Lemma source',10,b=True);t(.59,.67,'Coverage ↑',10,b=True,ha='right');t(.773,.67,'Good links kept ↑',10,b=True,ha='right');t(.97,.67,'Bad links kept ↓',10,b=True,ha='right')
for i,(k,label) in enumerate([('Rebuild','Rebuild alone'),('Morphalou','Morphalou alone'),('Fallback','Morphalou + fallback')]):
 y=.54-.15*i; v=r[k]; c=['#687c95','#2458ac','#087868'][i]
 t(.035,y,label,11,b=True);ax=fig.add_axes([.275,y-.024,.214,.048]);ax.barh([0],[100],color='#e7edf4');ax.barh([0],[100*v[0]/r['total'][0]],color=c);ax.set_xlim(0,100);ax.axis('off')
 t(.59,y,f'{100*v[0]/r["total"][0]:.3f}%',11,c,True,'right')
 for x,j in [(.773,2),(.97,3)]:t(x,y,f'{v[j]} / {r["total"][j]}',11,'#ac4337' if j==3 and v[j] else ink,True,'right')
t(.035,.075,'Coverage counts any matching entry. The link checks are handpicked examples, not an accuracy estimate.',10)
fig.savefig(p/'pilot.png',dpi=170)
