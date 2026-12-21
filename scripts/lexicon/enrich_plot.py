"""Plot alternative catalog scopes, including the effect of gloss length."""
import json
import sys
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

folder = Path(sys.argv[1])
data = json.loads((folder/"costs.json").read_text())
fig, (a,b) = plt.subplots(1,2,figsize=(11,5),gridspec_kw={"width_ratios":[1.15,1]})
fig.subplots_adjust(left=.165,right=.97,top=.73,bottom=.22,wspace=.44)
ink,green,blue="#19334d","#00756a","#47668a"
fig.text(.025,.91,"Dictionary enrichment  /  Luna Batch",fontsize=18,weight="bold",color=ink)
fig.text(.025,.835,"Estimated USD for drafting and verification   •   99 Core Shelf titles in five languages plus seven PUD corpora",fontsize=11,color=blue)
labels = {"pud":"Corpus only","focused":"Focused","catalog":"Shelf only","combined":"All observed"}
for i,key in enumerate(labels):
    lo,mid,hi=[sum(r[n]["batch"] for r in data[key]) for n in ("8","16","32")]
    c=green if key=="focused" else blue
    a.plot([lo,hi],[i,i],lw=4,color=c,alpha=.42)
    a.scatter(mid,i,s=70,c=c,zorder=3)
    a.text(mid,i-.19,f"${mid:.2f}",ha="center",color=c,weight="bold")
a.set_yticks(range(4),labels.values())
a.set_ylim(3.45,-.72)
a.set_xlim(0,28)
a.set_title("Alternative scopes",loc="left",color=ink,weight="bold",pad=10)
a.set_xticks([0,5,10,15,20,25])
names=dict(en="English",fr="French",de="German",es="Spanish",it="Italian",ar="Arabic",ko="Korean")
values={r["language"]:r["16"]["batch"] for r in data["focused"]}
for i,k in enumerate(names):
    b.barh(i,values[k],height=.59,color=green)
    b.text(values[k]+.07,i,f"${values[k]:.2f}",va="center",fontsize=10,color=ink)
b.set_yticks(range(7),names.values())
b.invert_yaxis()
b.set_xlim(0,4.45)
b.set_title("Focused by headword language",loc="left",color=ink,weight="bold",pad=10)
for ax in (a,b):
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="x",color="#e6edf2")
    ax.tick_params(length=0,pad=7,labelcolor=ink)
    ax.xaxis.set_major_formatter(StrMethodFormatter("${x:.0f}"))
fig.text(.025,.096,"Dots assume 16 tokens per gloss. Lines span 8–32 tokens. The scopes overlap and should not be added.",fontsize=10,color=blue)
fig.text(.025,.039,"Focused includes corpus matches or words found in multiple books, excluding senses marked uncommon.",fontsize=10,color=blue)
fig.savefig(folder/"costs.png",dpi=180)
