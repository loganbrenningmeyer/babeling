"""Plot the complete catalog replay and paired challenge-set results."""
import ast
import csv
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

out = Path(__file__).resolve().parent
stats = Counter()
lines = []
for lang in ('fr','it','de','en','es'):
    row, total = (out / 'by-language' / (lang + '.log')).read_text().splitlines()
    key, values = row.split(' ',1)
    assert key == lang and ast.literal_eval(total[4:]) == ast.literal_eval(values)
    stats.update(ast.literal_eval(values))
    lines.append(row)
assert stats['books'] == 50 and stats['paragraphs'] == 74969
(out/'release-replay.log').write_text('\n'.join(lines + ['all '+str(dict(stats))])+'\n')
labels = {'semicolon':'Semicolon','colon':'Colon','ellipsis':'Ellipsis','comma':'Comma',
          'opening mark':'Opening mark','closing quote':'Closing quote','elision':'Italian elision','hyphen':'Hyphen','other':'Other'}
counts = sorted([(stats[k],v) for k,v in labels.items() if stats[k]], reverse=True)
changed = sum(n for n,_ in counts)
assert changed == stats['previous_boundaries'] - stats['remaining_boundaries']
ink, teal, gray, grid = '#182c37', '#09776e', '#809099', '#dce3e5'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':12,'text.color':ink,'axes.labelcolor':ink,'xtick.color':ink,'ytick.color':ink})
fig, ax = plt.subplots(figsize=(8.8,5.2))
fig.subplots_adjust(left=.24,right=.91,top=.80,bottom=.13)
fig.text(.03,.94,'Where sentence breaks were removed',fontsize=20,weight='bold')
fig.text(.03,.869,f'{changed:,} removals from {stats["previous_boundaries"]:,} within-paragraph breaks across 50 books.',fontsize=12)
values, names = zip(*counts)
ax.barh(names,values,color=teal,height=.56)
ax.invert_yaxis()
for i,v in enumerate(values):
    ax.annotate(f'{v:,}',(v,i),xytext=(5,0),textcoords='offset points',va='center',fontsize=11)
ax.set_xlim(0,max(values)*1.16)
ax.xaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
ax.set_xlabel('Removed boundaries',fontsize=11)
ax.grid(axis='x',color=grid);ax.set_axisbelow(True)
ax.spines[:].set_visible(False);ax.tick_params(length=0,pad=5)
fig.savefig(out/'catalog-changes.png',dpi=170);plt.close(fig)

rows = list(csv.DictReader((out/'paired-cases.tsv').open(),delimiter='\t'))
scores = {name:[r for r in rows if r['splitter']==name] for name in ('Previous','Repaired')}
assert [r['case'] for r in scores['Previous']] == [r['case'] for r in scores['Repaired']]
gains = sum(int(a['exact'])<int(b['exact']) for a,b in zip(*scores.values()))
losses = sum(int(a['exact'])>int(b['exact']) for a,b in zip(*scores.values()))
fig, axes = plt.subplots(1,3,figsize=(9.4,4.3))
fig.subplots_adjust(top=.68,bottom=.15,left=.07,right=.98,wspace=.4)
fig.text(.035,.89,'Accuracy on 32 labeled passages',fontsize=20,weight='bold')
fig.text(.035,.79,f'{gains} passages became fully correct. {losses} previously correct passages regressed.',fontsize=12)
for ax,key,title,limit in zip(axes,['exact','extra','missed'],['Exact passages ↑','Extra breaks ↓','Missed breaks ↓'],[32,12,5]):
    totals = [sum(int(r[key]) for r in arr) for arr in scores.values()]
    bars = ax.bar(['Previous','Repaired'],totals,color=[gray,teal],width=.57)
    ax.set_ylim(0,max(limit,max(totals))*1.15);ax.set_title(title,loc='left',fontsize=13)
    ax.bar_label(bars,padding=3,fontsize=13,weight='bold')
    ax.spines[:].set_visible(False);ax.axhline(0,color=grid);ax.set_yticks([])
    ax.tick_params(length=0)
fig.savefig(out/'challenge-accuracy.png',dpi=170);plt.close(fig)
print(stats)
for k,arr in scores.items(): print(k, [sum(int(r[field]) for r in arr) for field in ('exact','extra','missed')])
