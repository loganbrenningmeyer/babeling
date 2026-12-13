from check import *
import sys
for i in map(int,sys.argv[1:]):
 b,n,s,l,pg,x=case(files[i]);a=lines(read(pg/(s+'.json')));t=lines(x['draft'])
 keys=re.findall(r'p\d+s\d+',x['reason'])[:2]
 if not keys:keys=['p2s4' if i==4 else 'p1s10']
 print(i,'blanks',[k for k,v in t.items() if not v.strip()])
 for k in a:
  if any(k==q or (k.split('s')[0]==q.split('s')[0] and abs(int(k.split('s')[1])-int(q.split('s')[1]))<=1) for q in keys):
   print(k,a[k][:105],'=>',t[k][:115])
