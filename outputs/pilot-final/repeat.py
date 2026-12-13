from review import *
import re
def repeats(text):
 words=re.findall(r'\w+',text.lower());seen={};result=[]
 for i in range(len(words)-11):
  key=tuple(words[i:i+12])
  if key in seen and i-seen[key]>=12 and (not result or i>=result[-1][1]+12):result.append([seen[key],i,' '.join(key)])
  seen[key]=i
 return result
with open('repeat.tsv','w') as out:
 for f in sorted(d.glob('*/pages/*.gz')):
  doc=json.load(gzip.open(f))['documents'];src=next(iter(doc.values()))['original_lang'];s=doc[src]['pages'][0]['src_text'];old=repeats(s)
  for l,v in doc.items():
   if l==src:continue
   curr=repeats(v['pages'][0]['src_text'])
   if curr and not old:print(f.parents[1].name,int(f.name.split('.')[0]),src+'-'+l,*curr[0],sep='\t',file=out,flush=True)
