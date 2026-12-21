"""Projected single-word retrieval for the focused enrichment plan."""
import csv
import json
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.colors as mc
import numpy as np

folder=Path("outputs/catalog-enrichment/pairs")
names=dict(en="English",fr="French",de="German",es="Spanish",it="Italian",ar="Arabic",ko="Korean")
cmap=mc.LinearSegmentedColormap.from_list("gain",["#f2f6f8","#bde8e2","#52c6b9","#147e83","#163e61"])
data={l:json.loads((folder/f"{l}.json").read_text()) for l in names}
for source,title in [("pud","Multilingual corpus"),("catalog","Core Shelf catalog")]:
    langs=[l for l in names if source in data[l]]
    n=len(langs)
    gains=np.full((n,7),np.nan)
    labels={}
    with (folder/f"{source}.csv").open("w") as f:
        out=csv.writer(f)
        out.writerow(["reading","definition","tokens","current_hits","potential_hits","current_pct","potential_pct","gain_pp"])
        for i,l in enumerate(langs):
            for j,r in enumerate(names):
                if l==r:
                    continue
                a,b,total=data[l][source][r]
                assert 0<=a<=b<=total
                x,y=100*a/total,100*b/total
                gains[i,j]=y-x
                labels[i,j]=f"{x:.1f} → {y:.1f}%"
                out.writerow([l,r,total,a,b,round(x,3),round(y,3),round(y-x,3)])
    print(source,np.nanmean(gains))
    h=3.1+n*.85
    fig=plt.figure(figsize=(12,h))
    ax=fig.add_axes([.117,1.22/h,.859,n*.85/h])
    ink="#17334a"
    fig.text(.025,1-.42/h,title+"   /   Potential dictionary coverage",size=19,weight="bold",color=ink)
    fig.text(.025,1-.81/h,"Rows show the reading language. Columns show the language of the definition.",size=12,color=ink)
    fig.text(.025,1-1.13/h,"Bold numbers show percentage points gained. Smaller numbers show current → projected coverage.",size=11,color="#506476")
    img=ax.imshow(gains,cmap=cmap,vmin=0,vmax=90,aspect="auto")
    ax.set_xticks(range(7),names.values())
    ax.set_yticks(range(n),[names[l] for l in langs])
    ax.xaxis.tick_top()
    ax.tick_params(length=0,pad=9,labelsize=11,colors=ink)
    ax.spines[:].set_visible(False)
    for i in range(n):
        for j in range(7):
            g=gains[i,j]
            if np.isnan(g):
                ax.text(j,i,"—",ha="center",va="center",color="#a1b4c4")
                continue
            c="white" if g>=54 else ink
            ax.text(j,i-.13,f"+{g:.1f}" if g>=.05 else "<0.1",ha="center",va="center",color=c,fontsize=14,weight="bold")
            ax.text(j,i+.19,labels[i,j],ha="center",va="center",color=c,fontsize=10)
        ax.axhline(i+.5,color="white",lw=3)
    for j in range(7):
        ax.axvline(j+.5,color="white",lw=3)
    fig.text(.025,.80/h,"Denominator: word occurrences containing letters, including repeats. "+("PUD sample in each language." if source=="pud" else "99 books, five editions each."),size=10,color=ink)
    fig.text(.025,.50/h,"Assumes all focused gaps receive a usable gloss. Measures lookup availability only. These texts also informed selection.",size=10,color=ink)
    fig.savefig(folder/f"{source}.png",dpi=175)
    plt.close(fig)
