from verdict import *
import csv,html,hashlib
import matplotlib.pyplot as plt
receipts=json.load(open('repairs/overlay.json'))
post=json.load(open('post.json'))
edited={(v['book'],str(v['page']),v['pair']) for v in receipts}
assert len(edited)==len(post)==24
print('findings',[v for v in post if v['findings']])
baseline=sum(x[3]=='unlinked_span' and tuple(x[:3]) in edited for x in flags)
print('baseline',baseline,'changes',sum(len(v['edits']) for v in receipts))
extra=json.load(open('extra.json'))
with open('adjudication.tsv','w') as out:
 w=csv.writer(out,delimiter='\t')
 w.writerow(['signal ID','book','page','pair','signal','screen','second opinion','evidence','page staged'])
 for i in range(len(flags)+len(open('repeat.tsv').readlines())):
  b,n,k=key(i);v=verdict.get(i,{})
  w.writerow([i,b,n,k,flags[i][3] if i<len(flags) else 'repeat',results.get(i,'Same normalized source words'),v.get('decision',''),v.get('why',''),(b,n,k) in edited])
 for f in glob.glob('assisted/*.json'):
  for i,z in json.load(open(f)).items():
   if int(i)<4000:continue
   b,n,k=extra[int(i)-4000][:3];path=Path('confirm-extra')/(i+'.json')
   v=json.load(open(path)) if path.exists() else {}
   w.writerow([i,b,n,k,'expanded',z,v.get('decision',''),v.get('why',''),(b,str(n),k) in edited])
 for l in open('copies.tsv'):w.writerow(['prefix',*l.split('\t')[:3],'source prefix','manual','remove',l.strip(),True])
with open('changes.html','w') as f:
 print('<meta charset=utf-8><style>body{font:16px/1.55 system-ui;max-width:1120px;margin:32px auto;color:#203349}article{padding:1em;border-top:2px solid #258678}section{display:grid;grid-template-columns:1fr 1fr;gap:25px}h2{color:#176755}b{display:block;color:#466071}p{padding:12px;background:#f4f6fa}section p:last-child{background:#e8f6ef}</style><h1>Pilot 06 · staged editorial changes</h1>Original catalog reader pages. Green shows the proposed translation. Sentence numbers start at 1. These files have not been published.',file=f)
 for v in sorted(receipts,key=lambda x:(x['book'],x['page'])):
  b,n,k=v['book'],v['page'],v['pair'];rows=sentences(b,n,k)
  print(f'<article><h2>{b} · {n} · {k}</h2>',file=f)
  for j,a,z in sorted(v['edits']):
   print(f'<b>Sentence {j+1}</b>{html.escape(rows[j][0])}<section><p><b>Original translation</b>{html.escape(a)}</p><p><b>Staged</b>{html.escape(z)}</p></section>',file=f)
  print('</article>',file=f)
  raw=(Path('repairs')/v['path']).read_bytes()
  assert hashlib.sha256(raw).hexdigest()==v['sha256']
  p=json.loads(gzip.decompress(raw));old=json.load(gzip.open(d/v['path']))
  x,y=k.split('-')
  for l,doc in old['documents'].items():
   if l!=y:assert p['documents'][l]==doc
  for name,a in old['alignments'].items():
   if y not in name.split('-'):assert p['alignments'][name]==a
fig,ax=plt.subplots(figsize=(7,2.2));fig.subplots_adjust(left=.25,right=.94,top=.72,bottom=.24)
ax.barh([1,0],[baseline,0],height=.53,color=['#537095','#008375'])
ax.set_yticks([1,0],['Original Pilot','Staged repairs']);ax.set_xticks([]);ax.spines[:].set_visible(False);ax.tick_params(length=0)
for y,v in enumerate([0,baseline]):ax.text(v+.12,y,str(v),va='center',weight='bold')
fig.text(.045,.84,'Sparse alignment warnings on the same 24 page–language pairs',size=12,weight='bold')
fig.text(.045,.07,'Lower is better. Warnings are screening signals, not an accuracy score.',size=10)
fig.savefig('repair-results.png',dpi=160)
