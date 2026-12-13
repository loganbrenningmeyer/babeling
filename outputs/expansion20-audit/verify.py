from check import *
from hashlib import sha256
import html,collections
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
r=Path('recovery')
rows=read(r/'review.json')
counts=collections.Counter()
h=['''<meta charset="UTF-8"><title>Run 1 review</title><style>body{max-width:1060px;margin:5% auto;font:17px/1.5 system-ui;color:#193650}summary{padding:10px;cursor:pointer}details{border-top:1px solid #ddd}article{padding:12px 18px;background:#f5f8fa;margin:8px}del{color:#943729}ins{color:#0e695d;text-decoration:none}</style><h1>Run 1 · Translation decisions</h1><p>Manual review with local sentence ID, coverage and punctuation checks. No new model inference. Sombrero edits are examples for the rebuild only. Page numbers refer to the saved reader pages.</p>''']
esc=html.escape
for a in rows:
 b=a['book'];n=f"{a['page']:05}";l=a['target'];pg=root/b/'pages'/n
 stage=b.startswith('sombrero')
 d='Staged for rebuild' if stage else 'Corrected' if a['changes'] else 'Kept'
 counts[d]+=1
 p=(r/'staged'/b/n if stage else pg)/(l+'.json')
 assert sha256(p.read_bytes()).hexdigest()==a['result_hash']
 src=pg/(a['source']+'.json')
 assert sha256(src.read_bytes()).hexdigest()==a['source_hash']
 t=lines(read(p));s=lines(read(src))
 assert list(t)==list(s) and all(v.strip() for v in t.values()) and not a['coverage'] and not a['alignment']
 h.append(f"<details><summary>{d} · {b} · p. {int(n)} · {a['source']} → {l}</summary><p>{esc(a['decision'].split('|')[-1])}</p>")
 for k in a['changes'] or [a['decision'].split('|')[1]]:
  old='<p><del>'+esc(a['changes'][k][0] or '[blank]')+'</del></p>' if k in a['changes'] else ''
  h.append(f'<article><b>{k}</b> {esc(s[k])}{old}<p><ins>{esc(t[k])}</ins></p></article>')
 h.append('</details>')
(r/'index.html').write_text(''.join(h))
print(counts)
missing=collections.Counter()
for f in root.glob('*/manifest.json'):
 m=read(f)
 for i in range(1,m['pages']+1):
  names={p.stem for p in (f.parent/'pages'/f'{i:05}').glob('*.json')}
  miss=set(m['languages'])-names
  if miss:assert f.parent.name.startswith('sombrero')
  missing['translations']+=len(miss)
  for u,v in m['pairs']:
   if u+'-'+v not in names:missing['waiting on source' if miss else 'ready']+=1
print(missing)
fig,ax=plt.subplots(figsize=(8,2.3))
for j,(k,c) in enumerate(zip(['Corrected','Kept','Staged for rebuild'],['#146c69','#436897','#b46624'])):
 ax.barh(2-j,counts[k],color=c,height=.57)
 ax.text(counts[k]+.35,2-j,str(counts[k]),va='center',weight='bold')
ax.set_yticks([2,1,0],['Corrected locally','Kept after review','Awaiting clean EPUB'])
ax.set_xlim(0,22);ax.set_xticks([]);ax.tick_params(length=0,pad=8);ax.spines[:].set_visible(False)
fig.suptitle('Run 1  /  34 reviewed page translations',x=.03,ha='left',weight='bold',fontsize=14)
fig.tight_layout();fig.savefig(r/'decisions.png',dpi=150)
