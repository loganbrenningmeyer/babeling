from review import *
import csv,html
from matplotlib import pyplot as plt
holds={('jane-eyre',478,'en-es'):(18,'Remove the two extra questions from the first slot. Keep both following translations.'),('dorian-gray',25,'en-de'):(0,'The German repeats the outcome about joy and the Hellenic ideal. Keep the conditional and one outcome.'),('alice-in-wonderland',26,'en-es'):(9,'Move the rest of the bottle sentence out of the wish to grow larger.'),('i-promessi-sposi',150,'it-es'):(11,'The explanation of the greeting moved to the following slot. Review the source exclamation split before redistributing.'),('i-promessi-sposi',410,'it-es'):(11,'Move the clause ending in por hoy before the next question. Review the interrupting attribution.')}
with open('review.html','w') as f:
 print('<meta charset=utf-8><style>body{font:17px/1.5 system-ui;max-width:1080px;margin:auto;padding:30px}td,th{width:50%;padding:12px;text-align:left;vertical-align:top;border-bottom:1px solid #ddd}h2{color:#146860}tr.hot{background:#fff3d7}</style><h1>Pilot 06 · editorial review</h1>Candidate reader page numbers. Highlighted rows start the passages to review. All wording predates realignment. No edits applied.',file=f)
 for (b,n,k),(i,note) in holds.items():
  print(f'<h2>{b} · {n} · {k}</h2>{note}<table><tr><th>Original</th><th>Translation</th></tr>',file=f)
  for j,(a,z) in enumerate(sentences(b,n,k)):
   if i-1<=j<=i+2:print('<tr class="'+('hot' if j==i else '')+'"><td>'+html.escape(a)+'</td><td>'+html.escape(z)+'</td></tr>',file=f)
  print('</table>',file=f)
with open('findings.tsv','w') as f:
 w=csv.writer(f,delimiter='\t');w.writerow(['book','reader page','pair','signal','evidence (JSON)'])
 for b,n,k,reason,*extra in flags:w.writerow([b,n,k,reason,json.dumps(extra,ensure_ascii=False)])
assert counts['done']==50 and counts['directions']==103768 and counts['pages']==13038 and all(e['result']=='pass' for e in json.load(open('boundaries.json')))
print(counts,len(flags),len(set(tuple(x[:3]) for x in flags if x[3]=='unlinked_span')),len(open('repeat.tsv').readlines()))
fig,ax=plt.subplots(figsize=(8,2.65));ax.axis('off');ax.set(xlim=(0,1),ylim=(-.6,3.65))
fig.subplots_adjust(left=.03,right=.97,bottom=.06,top=.78)
fig.text(.03,.88,'Pilot 06   /   Structural checks passed',fontsize=15,weight='bold',color='#16344a')
for i,(k,v) in enumerate([('Book manifests',50),('Reader pages including illustrations',13038),('Directional text records',103768),('Historical boundary corrections',383)]):
 ax.text(0,3-i,k,va='center',size=10);ax.barh(3-i,.275,left=.455,height=.32,color='#107d72');ax.text(1,3-i,f'{v:,} / {v:,}',va='center',ha='right',weight='bold',size=10)
fig.text(.03,.035,'These checks measure data integrity. Translation and word-link accuracy require separate review.',size=9,color='#385368')
fig.savefig('checks.png',dpi=150)
