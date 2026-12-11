import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
names = {"en":"English","fr":"French","de":"German","es":"Spanish","it":"Italian"}
summary = []
all_changes = []
for lang in names:
    data=json.loads((out/(lang+".json")).read_text())
    changed=data["changed_pages"]
    split_pages=sum(any(p["added"] for p in page["changes"]) for page in changed)
    all_changes.extend(changed)
    summary.append(dict(lang=lang,total=data["pages_checked"],changed=len(changed),
                        split_pages=split_pages,pairs=sum(len(r["targets"]) for r in changed)))
assert sum(r["total"] for r in summary)==12955
summary.sort(key=lambda r:-r["changed"])
candide=[r for r in all_changes if r["book"]=="candide" and r["page"]==15]
assert len(candide)==1
print(summary)
print("affected books",len({r["book"] for r in all_changes}),"candide",len([r for r in all_changes if r["book"]=="candide"]))
print("total",len(all_changes),sum(r["pairs"] for r in summary),sum(r["split_pages"] for r in summary))
(out/"summary.json").write_text(json.dumps(summary,indent=2))
fig,ax=plt.subplots(figsize=(8.0,4.2))
fig.subplots_adjust(left=.16,right=.78,top=.73,bottom=.16)
fig.text(.035,.89,"Catalog pages with changed sentence boundaries",fontsize=17,weight="bold",color="#182c37")
fig.text(.035,.79,"Share of released source pages within each original language",fontsize=12,color="#344854")
for i,r in enumerate(summary):
    pct=100*r['changed']/r['total']
    ax.barh(i,100,color="#ebf0f2",height=.55)
    ax.barh(i,pct,color="#09776e",height=.55)
    ax.text(102,i,f"{r['changed']:,} / {r['total']:,}",va="center",fontsize=11,color="#182c37")
ax.set_yticks(range(len(summary)),[names[r["lang"]] for r in summary])
ax.set_xlim(0,100);ax.invert_yaxis();ax.set_xticks([0,25,50,75,100],["0%","25%","50%","75%","100%"])
ax.tick_params(length=0,pad=6);ax.spines[:].set_visible(False)
fig.savefig(out/"migration-scope.png",dpi=160)
