from check import *
import sys
for arg in sys.argv[1:]:
 i,*k=arg.split(':'); b,n,s,l,pg,x=case(files[int(i)]);a=lines(read(pg/(s+'.json')));t=lines(x['draft'])
 print(i)
 for key,v in a.items():
  if not k or re.fullmatch(k[0],key):print(key,v[:int(k[1]) if len(k)>1 else None],'|',t[key][:int(k[1]) if len(k)>1 else None])
