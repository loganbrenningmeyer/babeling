import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
out=Path(__file__).resolve().parent
rows=json.loads((out/'results.json').read_text())
rules=['Shipped','Cutoff 0.90','Mutual best','Distant competitors']
labels=['Shipped (0.725)','Higher cutoff (0.90)','Mutual best','Distant competitors']
fig,axes=plt.subplots(1,2,figsize=(10,4.4),sharey=True)
fig.subplots_adjust(top=.75,left=.18,right=.97,bottom=.24,wspace=.23)
fig.text(.04,.94,'How many extra and missed links does each rule produce?',weight='bold',fontsize=18)
fig.text(.04,.85,'144 annotated English → German, Spanish and Italian pairs  ·  Same 2,916 sure links in each panel',fontsize=10)
for ax,group in zip(axes,['Original','Joined triples']):
    def total(rule,field):
        return sum(r[field] for r in rows if r['rule']==rule and r['group']==group)
    for i,rule in enumerate(rules):
        for field,delta,color in [('fp',-.15,'#357084'),('fn',.15,'#a75a33')]:
            value=total(rule,field)
            ax.barh(i+delta,value,height=.26,color=color,label=('Extra links' if field=='fp' else 'Missed sure links') if i==0 else None)
            ax.text(value+9,i+delta,str(value),va='center',fontsize=9)
    ax.set_xlim(0,850);ax.set_yticks(range(4),labels);ax.tick_params(length=0)
    ax.set_xlabel('Link count   ·   lower is better');ax.set_title('Original sentence pairs' if group=='Original' else 'Same pairs joined in triples',loc='left',weight='bold')
    ax.spines[['top','right','left']].set_visible(False)
axes[0].invert_yaxis()
fig.legend(*axes[0].get_legend_handles_labels(),loc='lower center',ncol=2,frameon=False)
fig.savefig(out/'decoder-comparison.png',dpi=160)
