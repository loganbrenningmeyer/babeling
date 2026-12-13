from review import *
import re
def lex(t):return re.findall(r'\w+',t.lower())
with open('copies.tsv','w') as out:
 for f in sorted(d.glob('*/pages/*.gz')):
  p=json.load(gzip.open(f));src=next(iter(p['documents'].values()))['original_lang']
  for k,a in p['alignments'].items():
   x,y=(a['src'],a['tgt']) if k.startswith(src) else (a['tgt'],a['src'])
   def lines(side):
    for i in range(len(side['sentToWordIds'])):
     yield ''.join(side['words'][j]+side['spaces'][j] for j in side['sentToWordIds'][str(i)]).strip()
   for i,(s,t) in enumerate(zip(lines(x),lines(y))):
    if len(s)>=8 and t.startswith(s) and len(t)>len(s)*1.5 and len(lex(s))>=3:print(f.parents[1].name,int(f.name.split('.')[0]),k,i,s[:65],t[len(s):][:55],sep='\t',file=out)
