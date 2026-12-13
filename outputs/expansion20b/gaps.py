from span import *
import sys
for arg in sys.argv[1:]:
 i,l=int(arg[:-2]),arg[-2:]
 b,n,sid=list(flags)[i];d=root/b;source=read(d/'manifest.json')['source'];pg=d/'pages'/f'{n:05}'
 print(i,b,n,l)
 for lang in [source,l]:
  a=list(lines(read(pg/(lang+'.json'))).values())
  print(' | '.join(t[:58] for t in a[max(0,sid-1):sid+2]))
