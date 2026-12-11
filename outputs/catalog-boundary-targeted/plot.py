import json
from pathlib import Path
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parent
m=json.loads((root/'manifest.json').read_text())
assert m['verified']['verified_sites']==383 and 'curated.jsonl.gz' in m['files']
fig,ax=plt.subplots(figsize=(8.2,3.35))
fig.subplots_adjust(left=.27,bottom=.24,top=.77,right=.90)
values=[383,86,0]
ax.barh(range(3),values,height=.45,color=['#8695a2','#ce8a39','#14766d'])
ax.scatter([0],[2],s=42,color='#14766d',zorder=3)
for n,v in enumerate(values):ax.text(v+6,n,str(v),va='center',weight='bold',fontsize=13)
ax.set_yticks(range(3),['Staged baseline','After automated sweep','After targeted pass'])
ax.invert_yaxis();ax.set_xlim(-2,420)
ax.set_xlabel('Flagged source boundaries remaining  ·  lower is better',fontsize=10)
ax.grid(axis='x',alpha=.14);ax.set_axisbelow(True)
ax.spines[['right','top','left']].set_visible(False);ax.tick_params(axis='y',length=0)
fig.text(.04,.91,'All 383 flagged catalog boundaries now pass',weight='bold',fontsize=16)
fig.text(.04,.82,'Same source sites at each stage, verified in all four translations',fontsize=10)
fig.savefig(root/'remaining-sites.png',dpi=160)
