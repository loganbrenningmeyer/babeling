from pathlib import Path
import json,unicodedata
def norm(w):return unicodedata.normalize('NFC',w.lower().replace('’',"'").replace('œ','oe'))
for p in Path('second').glob('*.conllu'):
 l=p.name[:2]
 words,freq,_,checks=json.load(open(l+'.json'))
 gold=[]
 for line in p.read_text().splitlines():
  z=line.split('\t')
  if z[0].isdigit() and z[2]!='_' and any(c.isalpha() for c in z[1]):gold.append([norm(z[1]),norm(z[2]),z[3]])
 words=set(words)|{w for w,k,p in gold}
 Path('second/'+l+'.json').write_text(json.dumps([sorted(words),freq,gold,checks]))
 if l=='de':Path('german').write_text('\n'.join(sorted(words|{w.capitalize() for w in words}))+'\n')
