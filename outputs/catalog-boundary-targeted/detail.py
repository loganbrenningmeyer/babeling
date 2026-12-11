from extract import *
ev=read(D/'events.json')
for line in gzip.open(D/'baseline.jsonl.gz','rt'):
 r=json.loads(line)
 for k in r['ks']:
  e=ev[k]
  if k not in [23,24,25,28,32,34,35,36,37,38,39,40,41,44,46,62,70,76,18,6,15]:continue
  for lang,a in r['pairs'].items():
   if k in [6,15,62] and lang!='fr' or k==70 and lang!='it' or k==76 and lang not in ['de','fr']:continue
   p,q=a['src'],a['tgt'];i=pos(p,e,(e['wanted'] or e['cuts'])[0]);s=p['sentIds'][i]
   if e['wanted']:
    j=read(D/'proposals.json')[str(k)][lang]['j'];print(k,lang,j,[(z,q['words'][z]) for z in range(max(0,j-5),min(len(q['words']),j+9))]);continue
   print(k,lang,repr(' '.join(span(q,q['sentToWordIds'][str(h)]) for h in (s-1,s))))
