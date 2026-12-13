from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from collections import Counter
import json,csv,base64
d=Path(__file__).parent
def read(name):return json.loads((d/(name+'.json')).read_text())
a,b,c,r,n=map(read,['prod','new','census','reader','noise'])
pairs=r['results']
allrows=sum(map(Counter,pairs.values()),Counter())
eng=sum((Counter(v) for k,v in pairs.items() if k.endswith('-en')),Counter())
langs={'fr':'French','de':'German','it':'Italian','es':'Spanish','en':'English'}
ink='#17273b';sub='#54647b';blue='#2064b0';green='#007c66';red='#b34734';grey='#8493a7'
def create(title,note,rows,labels,footer,file):
 fig=plt.figure(figsize=(10.6,2.1+.62*len(rows)),facecolor='white')
 h=fig.get_figheight()
 def t(x,y,s,size=11,color=ink,bold=False,ha='left'):
  fig.text(x,1-y/h,s,fontsize=size,color=color,weight='bold' if bold else 'normal',ha=ha,va='center')
 t(.025,.31,title,18,ink,True);t(.025,.65,note,10.3,sub)
 for x,l,col in zip([.025,.605,.769,.969],labels,[ink,grey,blue,ink]):t(x,1.08,l,10.6,col,True,'left' if x<.1 else 'right')
 for i,(name,old,new,fmt,delta,up) in enumerate(rows):
  y=1.54+i*.62
  t(.025,y,name,11.3)
  ax=fig.add_axes([.302,1-(y+.19)/h,.163,.38/h]);ax.set_xlim(0,max(old,new)*1.04);ax.set_ylim(-.5,1.5)
  ax.barh([1,0],[old,new],height=.63,color=[grey,blue]);ax.axis('off')
  for x,v,col in zip([.605,.769],[old,new],[ink,blue]):t(x,y,fmt(v),11.4,col,True,'right')
  t(.969,y,delta,11,green if (new>old)==up else red,True,'right')
  fig.add_artist(plt.Line2D([.025,.975],[1-(y+.31)/h]*2,transform=fig.transFigure,color='#e0e6ef',lw=.85))
 t(.025,h-.28,footer,9.7,sub)
 fig.savefig(d/(file+'.png'),dpi=175);plt.close(fig)
def rate(name,obj,key,up=True):
 old,new=[obj[p+'_'+key]*100/obj['n'] for p in ['old','new']]
 return name,old,new,lambda x:f'{x:.2f}%',f'{new-old:+.2f} pp',up
def volume(name,x,y,up=True,fmt=lambda x:f'{x:,}'):
 return name,x,y,fmt,f'{100*(y/x-1):+.1f}%',up
create('More language matches, fewer instant definitions','50 books  /  500 sampled pages  /  2,478,600 token–reference pairs across 20 reading directions',[
rate('Any dictionary match',allrows,'hit'),rate('Reference language match',allrows,'ref'),rate('Instant definition',allrows,'preview'),rate('Any preview incl. metadata',allrows,'metadata'),
volume('Mean candidate JSON size',*[allrows[t+'_chars']/allrows['n'] for t in ('old','new')],False,lambda x:f'{x:,.0f} chars'),
volume('Full SQLite file',a['bytes']/1e9,b['bytes']/1e9,False,lambda x:f'{x:.2f} GB'),
volume('Five-language trial¹',a['bytes']/1e9,read('subset')['bytes']/1e9,False,lambda x:f'{x:.2f} GB')],['Reader metric','Production','Rebuild','Change'],'Independent scales  ·  pp = percentage points  ·  ¹ Trial keeps all editions for five languages. Coverage ≠ accuracy.','reader-impact')
rows=[]
for k in langs:
 rows.append(volume(langs[k],a['languages'][k][0],b['languages'][k][0]))
create('Headword growth is concentrated in Italian and Spanish','Distinct headwords per reading language, counting each spelling once across parts of speech and editions',rows+[volume('Five languages',sum(x[0] for x in a['languages'].values()),sum(x[0] for x in b['languages'].values()))],['Language','Production','Rebuild','Change'],'Each bar pair starts at zero and uses its own scale. Counts include names, phrases and symbols.','headwords')
def table(headers,rows):
 return '<table><thead><tr>'+''.join(f'<th>{v}</th>' for v in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table>'
def chart(file):return '<img alt="'+file+'" src="data:image/png;base64,'+base64.b64encode((d/(file+'.png')).read_bytes()).decode()+'">'
html="""<!doctype html><meta charset=utf-8><title>Babeling dictionary comparison</title><style>body{font:16px/1.5 system-ui;margin:4% auto;max-width:1050px;padding:0 25px;color:#17273b}h2{margin-top:40px}table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:7px;text-align:right;border-bottom:1px solid #ddd}th{background:#eff4fa}td:first-child,th:first-child{text-align:left}img{width:100%}section{overflow:auto}p{max-width:88ch}</style>
<h1>Babeling dictionary comparison</h1><p>December 12, 2026 · The deployed Railway database versus the completed multilingual rebuild. All three ordered table hashes matched the production snapshot under Python 3.11.</p>"""
html+=chart('reader-impact')+'<h2>Complete database inventory</h2>'
html+=table(['All languages','Production','Rebuild','Net change'],[[label,f'{a[k]:,}',f'{b[k]:,}',f'{b[k]-a[k]:+,}'] for k,label in [('headwords','Language + headword'),('lexemes','Language + headword + part of speech'),('dict_entries','Entry rows including editions'),('senses','Stored senses across editions'),('dict_forms','Form → lemma links'),('dict_form_entries','Form records with part of speech')]])
html+='<p>The builds differ in source snapshots, import logic and edition coverage. The net gains cannot be attributed solely to recovering overwritten entries. Senses can describe the same meaning in different languages.</p>'+chart('headwords')
html+=table(['Language','Added','Lost','English gloss before','English gloss after','Median candidates before → after'],[[langs[k],f"{v['gain']:,}",f"{v['loss']:,}",*(f'{j:,}' for j in v['editions']['en']),f"{n[k]['0_sizes'][0]:g} → {n[k]['1_sizes'][0]:g}"] for k,v in c.items()])
html+='<h2>Reading language → reference language</h2><p>Match means at least one candidate in the requested language. Instant means all returned senses meet the existing preview rule. An incorrect form link can inflate match rates. Candidate size is the mean JSON character count after the ten-sense cap per row.</p>'
headers=['Direction','Tokens','Match before','Match after','Instant before','Instant after','Chars before','Chars after']
rows=[]
for k,v in sorted(pairs.items()):
 rows.append([k.replace('-',' → '),v['n'],*[f"{100*v[t+'_'+m]/v['n']:.3f}%" for m in ('ref','preview') for t in ('old','new')],*[round(v[t+'_chars']/v['n']) for t in ('old','new')]])
html+='<section>'+table(headers,rows)+'</section>'
with (d/'directions.csv').open('w') as f:
 w=csv.writer(f);w.writerow(headers);w.writerows(rows)
html+='<p>Using only the English entries for agreement would yield 45,185 eligible English previews (9.14%) instead of 1,193 (0.24%). This is an unvalidated simulation that can conceal ambiguity. Restricting candidates to the reference language alone does not guarantee correctness.</p>'
html+='<h2>Candidate overload</h2><p>Largest contributors to total candidate volume in the sample. Counts are entry rows, not distinct meanings. Examples include function words incorrectly treated as inflected forms.</p>'
html+=table(['Language','Word','Candidates','Lemma keys','Occurrences'],[[langs[l],w,f'{v:,}',f'{m:,}',f'{f:,}'] for l in langs for _,w,v,m,f in n[l]['1_top'][:3]])
html+='<h2>Method</h2><p>Ten randomly sampled pages per book from the local pilot-06-251-v1 catalog mirror, seed 20261212. Used aligned reader tokens containing a letter, lowercased as in the API. Both directions of every available pair were evaluated. Each reference language counts separately. Repeated words count in proportion to occurrences. This is a catalog sample, not user click traffic. No model was called and no sense was graded.</p>'
html+='<p>Current reader preview requires every candidate to have the reference language and the same nonempty gloss across all senses. In the English-reference subset, '+f"{eng['new_ref']:,} of {eng['n']:,}"+' token occurrences returned some English candidate but only '+f"{eng['new_preview']:,}"+' received an instant gloss.</p>'
if (d/'subset.json').exists():
 html+=f"<p>Local five-language trial using all five gloss editions and the original indexes, without filtering suspect forms, occupied {read('subset')['bytes']/1e9:.2f} GB. The deployed volume has 4.84 GB total with 1.37 GB free before replacement. Staging and rollback space must also be planned.</p>"
(d/'comparison-before-v3.html').write_text(html)
