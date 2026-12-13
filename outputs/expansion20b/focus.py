from check import *
import sys
for i in range(*map(int,sys.argv[1:])):
 b,n,s,l,pg,x=case(files[i]);t=lines(x.get('draft',{'paragraphs':[]}));a=lines(read(pg/(s+'.json')))
 reason=re.sub(r'^.*?repair: |Coverage repair needs review: ','',x['reason']);ks=re.findall(r'p\d+s\d+',reason)
 blank=[k for k,v in t.items() if not v.strip()]
 print(i,l,','.join(blank),reason[:103])
