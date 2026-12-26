"""Create nested speaker-balanced German corpora, keeping cut candidates first."""
import json, random, tarfile,sys,io
from mfa_snapshot import OUT,review,query,RUN,digest,WORD
from collections import defaultdict
root=OUT.parents[1]/'batch345'
root.mkdir(exist_ok=True)
review.prepare()
rng=random.Random(345)
groups=defaultdict(dict)
for r,_ in json.loads((OUT/'baseline.json').read_text()):
 if r['location'][2]!='de':continue
 for s in r['sentences']:
  if s['state'] in ('needs_isolation','neighbor_review','listen','process_cut'):
   h=(s.get('parent') or s['take'])[2]
   groups[r['voice']].setdefault(h,[]).append(s['text'])
db=defaultdict(dict)
for v,h,t in query(f"""select json_build_array(voice,encode(s.master_sha,'hex'),requested_text)
from audio_source s join audio_take using(lookup_sha,master_sha) where kind='passage' and lang='de' and s.attempt<2 and encode(edition_sha,'hex')='{RUN}' order by 1::text,voice,s.source_job"""):
 db[v][h]=t
ids=[]
for v in sorted(db):
 first=sorted(set(groups[v])&set(db[v]));rng.shuffle(first)
 rest=sorted(set(db[v])-set(first));rng.shuffle(rest)
 ids.append([(v,h) for h in first+rest])
items={h:[v,db[v][h],groups[v].get(h,[])] for pair in zip(*ids[:2]) for v,h in pair}
items=dict(list(items.items())[:4800])
assert len(items)==4800
(root/'items.json').write_text(json.dumps(items))
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as tf:
 data=json.dumps({h:[v,' '.join(WORD.findall(t)).lower()] for h,(v,t,_) in items.items()}).encode()
 info=tarfile.TarInfo('items.json');info.size=len(data);tf.addfile(info,io.BytesIO(data))
 for h in items:
  p=review.stores['original']/h[:2]/h[2:4]/(h+'.flac')
  assert digest(p.read_bytes())==h
  tf.add(p,arcname=h+'.flac')
