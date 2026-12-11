import csv,json,statistics
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
out=Path(__file__).resolve().parent
r=json.loads((out/'checks.json').read_text())
timings=[float(x['s8']) for x in csv.DictReader(open('work/matched-t4/batching/summary.csv'))]
count=sum(x['pairs'] for x in json.load(open('outputs/catalog-boundary-migration/summary.json')))
rate=0.000150+0.0000131+8*0.00000222
costs=[x*rate*count for x in (min(timings),statistics.mean(timings),max(timings))]
print(costs,rate,statistics.mean(timings))
fig,(a,b)=plt.subplots(1,2,figsize=(9,3.8),gridspec_kw={'width_ratios':[1,1.5]})
fig.subplots_adjust(top=.72,left=.08,right=.95,bottom=.21,wspace=.35)
fig.text(.045,.9,'Candide pilot and catalog alignment cost',fontsize=19,weight='bold',color='#182c37')
a.set_title('Sentence slots on page 15',fontsize=12,loc='left')
bars=a.bar(['Released','Repaired'],[r['old_slots'],r['new_slots']],color=['#82949c','#08796e'],width=.56)
a.set_ylim(0,20);a.bar_label(bars,padding=2,weight='bold');a.set_yticks([])
b.set_title(f'Warm T4 cost · {count:,} full page-pairs',fontsize=12,loc='left')
bars=b.bar(['Fastest\npage rate','Mean\npage rate','Slowest\npage rate'],costs,color=['#99b3bc','#08796e','#99b3bc'],width=.57)
b.set_ylim(0,max(costs)*1.22);b.set_yticks([]);b.bar_label(bars,labels=[f'${x:.2f}' for x in costs],padding=2,weight='bold')
for ax in (a,b):
 ax.spines[:].set_visible(False);ax.axhline(0,color='#b7c4c8');ax.tick_params(length=0)
fig.savefig(out/'pilot-and-cost.png',dpi=160)
