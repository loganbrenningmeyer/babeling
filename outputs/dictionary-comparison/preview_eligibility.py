from pathlib import Path
import json
import matplotlib.pyplot as plt
base=Path(__file__).parent
data=json.loads((base/'reader.json').read_text())['results']
rows=[data[k+'-en'] for k in ['fr','it','de','es']]
fig,ax=plt.subplots(figsize=(9,3.65))
fig.subplots_adjust(left=.235,right=.96,top=.72,bottom=.23)
fig.text(.04,.895,'Which words qualify for an instant English gloss?',fontsize=17,weight='bold')
fig.text(.04,.79,'Current rule',color='#775131',weight='bold')
fig.text(.27,.79,'Check agreement within English entries only',color='#2359a0',weight='bold')
for i,r in enumerate(rows):
 for key,offset,c in [('new_preview',-.165,'#986941'),('new_ref_agree',.165,'#2359a0')]:
  v=r[key]*100/r['n']
  ax.barh(i+offset,v,height=.26,color=c)
  ax.text(v+.16,i+offset,f'{v:.2f}%',va='center',fontsize=10,color=c)
ax.set_yticks(range(4),[f"{l}  ({r['n']:,})" for l,r in zip(['French','Italian','German','Spanish'],rows)])
ax.set(xlim=(0,13.7),ylim=(3.45,-.45))
ax.set_xticks([0,3,6,9,12],['0%','3%','6%','9%','12%'])
ax.spines[:].set_visible(False)
ax.tick_params(length=0,pad=6)
ax.set_axisbelow(True)
ax.grid(axis='x',color='#e2e4eb')
fig.text(.04,.045,'Rebuilt dictionary  •  Share of sampled word occurrences, including repeats  •  Measures eligibility only',fontsize=10,color='#424750')
fig.savefig(base/'preview_eligibility.png',dpi=180)
