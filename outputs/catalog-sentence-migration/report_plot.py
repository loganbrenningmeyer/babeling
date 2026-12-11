"""Plot released denominators and separate scope from the action on each changed target."""
from collections import Counter,defaultdict
import gzip,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_bytes())
scope=read(out.parent/'catalog-boundary-migration'/'summary.json')
with gzip.open(out/'final-overrides.json.gz','rt') as f:patches=json.load(f)
langs={'fr':'French','it':'Italian','de':'German','en':'English','es':'Spanish'}
cats=Counter('Revised passages' if v.get('rewritten') else 'Punctuation only' if v.get('punctuation_slots') else 'Word links only' for v in patches.values())
fig,axes=plt.subplots(1,2,figsize=(10.5,4.15),gridspec_kw={'width_ratios':[1.04,1]})
fig.subplots_adjust(left=.09,right=.94,top=.73,bottom=.21,wspace=.49)
fig.text(.025,.935,'Catalog sentence migration',fontsize=20,weight='bold',color='#18333d')
fig.text(.025,.84,'50 books checked   ·   4,436 source pages changed   ·   17,744 affected page–target pairs',fontsize=11,color='#445d66')
a=axes[0];a.set_title('Source pages changed',loc='left',weight='bold')
for i,r in enumerate(scope):
    pct=100*r['changed']/r['total']
    a.barh(i,100,color='#e8eff0',height=.54);a.barh(i,pct,color='#087c73',height=.54)
    a.text(104,i,f"{r['changed']:,} / {r['total']:,}",va='center',fontsize=9)
a.set_yticks(range(5),[langs[x['lang']] for x in scope]);a.invert_yaxis();a.set_xlim(0,141)
a.set_xticks([0,50,100],['0%','50%','100%'])
b=axes[1];b.set_title('Additional repairs',loc='left',weight='bold')
for i,label in enumerate(['Punctuation only','Word links only','Revised passages']):
    n=cats[label];b.barh(i,n,color=['#497b96','#518b76','#a66338'][i],height=.53)
    b.text(n+5,i,str(n),va='center',fontsize=10)
b.set_yticks(range(3),['Punctuation','Word links','Passage edits']);b.invert_yaxis();b.set_xlim(0,270)
b.set_xlabel('Page–target pairs');b.set_xticks([0,100,200])
for ax in axes:
    ax.spines[:].set_visible(False);ax.tick_params(length=0)
fig.text(.025,.048,'Left: each original language’s released pages.   Right: each exception counted once. Other affected pairs reused their text and word maps.',fontsize=8.8,color='#445d66')
fig.savefig(out/'migration-results.png',dpi=165)
