"""Compare challenge outcomes and review workload. No API calls."""
import json
from pathlib import Path
import matplotlib.pyplot as plt

folder=Path("outputs/enrichment-challenge")
def read(name):
    return [x for rows,_ in json.loads((folder/(name+".json")).read_text()) for x in rows]
rows=read("results")+read("audit")
for r,original in zip(rows, read("third")+read("audit-first"),strict=True):
    assert (r["uid"],r["candidate"])==(original["uid"],original["candidate"])
    r["first_review"]=original["revised"]
fig,ax=plt.subplots(figsize=(9,5.2))
fig.subplots_adjust(top=.73,left=.315,right=.88,bottom=.20)
fig.text(.035,.9,"Dictionary checks   /   Targeted live test",weight="bold",fontsize=18,color="#153047")
fig.text(.035,.81,"Existing checks",color="#687d98",weight="bold")
fig.text(.305,.81,"Extra review A",color="#00766b",weight="bold")
fig.text(.58,.81,"Extra review B · named fields",color="#a75b18",weight="bold")
for i,kind in enumerate(["historical","injected","control","audit"]):
    subset=[r for r in rows if r["kind"]==kind]
    for field,offset,col in [("baseline",-.23,"#687d98"),("first_review",0,"#00766b"),("revised",.23,"#a75b18")]:
        n=sum(r[field]==(kind=="control") for r in subset)
        y=i+offset
        ax.barh(y,n/len(subset),height=.19,color=col)
        ax.text(n/len(subset)+.017,y,f"{n}/{len(subset)}",va="center",color=col,weight="bold")
ax.set_yticks(range(4),["Prior failures caught","Injected errors caught","Valid controls kept","Prior approvals flagged"])
ax.set_xlim(0,1)
ax.invert_yaxis()
ax.set_xticks([])
ax.tick_params(length=0,pad=10)
ax.spines[:].set_visible(False)
fig.text(.035,.101,"Top three rows: higher is better. Bottom row: review workload on a separate sample, not confirmed errors.",fontsize=10)
fig.text(.035,.04,"Matched proposals across 12 directions. The examples informed prompt changes. No population accuracy estimate.",fontsize=9)
fig.savefig(folder/"comparison.png",dpi=170)
