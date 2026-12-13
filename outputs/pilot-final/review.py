import os,json,gzip,glob
from pathlib import Path
from collections import Counter
d=Path(os.environ['D'])
def sentences(b,n,k):
 p=json.load(gzip.open(d/b/'pages'/f'{int(n):05}.json.gz'));a=p['alignments'].get(k);sides=('src','tgt')
 if not a:a=p['alignments'][k[::-1]] if False else p['alignments']['-'.join(k.split('-')[::-1])];sides=sides[::-1]
 def line(p,i):return ''.join(p['words'][j]+p['spaces'][j] for j in p['sentToWordIds'][str(i)]).strip()
 return [[line(a[x],i) for x in sides] for i in range(len(a['src']['sentToWordIds']))]
flags=[json.loads(l) for f in sorted(glob.glob('*.jsonl')) for l in open(f)]
counts=sum([Counter(json.load(open(f))) for f in glob.glob('*.counts')],Counter())
if __name__=='__main__':
 print(counts)
 for b,n,k,i in [('jane-eyre',478,'en-es',18),('i-promessi-sposi',150,'it-es',11),('i-promessi-sposi',410,'it-es',12)]:
  for a,t in sentences(b,n,k)[i-1:i+3]:print(a[:82],'|',t[:165])
