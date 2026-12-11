import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
out=Path(__file__).resolve().parent
rows=list(csv.DictReader((out/'boundary-controls.tsv').open(),delimiter='\t'))
labels={'en':'English','fr':'French','de':'German','it':'Italian','es':'Spanish'}
fig,ax=plt.subplots(figsize=(6.7,3.8))
fig.subplots_adjust(left=.14,right=.88,top=.76,bottom=.18)
fig.text(.04,.92,'Boundary controls with every split correct',fontsize=17,weight='bold')
fig.text(.04,.83,'32 labeled examples   ·   Higher is better   ·   Number correct / examples',fontsize=10)
for i,(code,lang) in enumerate(labels.items()):
    r=[x for x in rows if x['language']==code]
    for key,delta,color in [('Previous',-.13,'#9eacb3'),('Repaired',.13,'#107e73')]:
        v=[int(x['exact']) for x in r if x['splitter']==key]
        ax.barh(i+delta,sum(v)/len(v),height=.23,color=color,label=key if i==0 else None)
        ax.text(sum(v)/len(v)+.02,i+delta,f'{sum(v)}/{len(v)}',va='center',fontsize=9)
ax.set(xlim=(0,1.15),yticks=range(5),yticklabels=labels.values())
ax.set_xticks([0,.5,1],['0%','50%','100%']);ax.invert_yaxis()
ax.spines[:].set_visible(False);ax.tick_params(length=0)
fig.legend(*ax.get_legend_handles_labels(),loc='lower center',ncol=2,frameon=False)
fig.savefig(out/'boundary-controls.png',dpi=160)
