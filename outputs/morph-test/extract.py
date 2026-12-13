import os,json,sys,gzip,unicodedata,collections,sqlite3
from pathlib import Path
def norm(w):return unicodedata.normalize('NFC',w.lower().replace('’',"'").replace('œ','oe'))
l=sys.argv[1];code=dict(en='eng',it='ita',de='deu',es='spa',fr='fra')[l]
words=set(json.load(open('second/'+l+'.json'))[0])
db=sqlite3.connect('file:../dictionary-20261213T020208Z/definitions.sqlite?immutable=1',uri=True)
result={}
heads={norm(w) for w, in db.execute('select distinct lemma from dict_entries where lang=?',(l,))}
def start(label):
 global lut
 lut=collections.defaultdict(set);result[label]=lut
def put(w,k):
 w=norm(w)
 if w in words and k:lut[w].add(norm(k))
start('Rebuild')
for w in words:
 if w in heads:put(w,w)
 for f in {w,w.replace("'","’"),w.replace("oe","œ")}:
  for k, in db.execute('select lemma from dict_forms where lang=? and form=?',(l,f)):put(w,k)
if l=='fr':
 start('Morphalou')
 for i,line in enumerate(open('../dict-options/fr.csv')):
  if i<15:continue
  x=line.rstrip().split(';')
  if len(x)<10:continue
  if x[0]:lemma=x[0];put(lemma,lemma)
  if x[9]:put(x[9],lemma)
if l=='it':
 start('Morph-it!')
 for line in open('current_version/morph-it_048.txt',encoding='latin1'):
  x=line.rstrip().split('\t')
  if len(x)>=3:put(x[0],x[1])
if l=='de':
 start('DWDSmor')
 for x in json.load(open('dw.json')):
  for a in x['analyses']:put(x['word'],a['lemma'])
if l=='en':
 os.environ['NLTK_DATA']=str(Path('nltk_data').resolve())
 from nltk.corpus import wordnet
 start('WordNet')
 for w in words:
  for pos in 'nvar':
   for k in wordnet._morphy(w,pos):put(w,k)
start('UniMorph')
for line in open(code+'.uni'):
 x=line.strip().split('\t')
 if len(x)>=3:put(x[1],x[0])
if l!='fr':
 start('Apertium')
 for line in gzip.open(code+'.gz','rt'):
  w,sep,v=line.partition(':')
  if not sep or v.startswith('<:') or norm(w) not in words:continue
  k=v.removeprefix('>:').split('<')[0].strip()
  if not k or k.startswith('_') or k=='prpers':continue
  put(w,k)
result['heads']=list(heads.intersection(words|{k for m in result.values() for vals in m.values() for k in vals}))
Path(l+'.maps').write_text(json.dumps(result,default=sorted))
print(l,[(k,len(v)) for k,v in result.items()])
