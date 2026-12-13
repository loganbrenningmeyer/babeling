from audit import *
from catalog_translation_validation import passage_candidates
def run(b):
 found=[]
 for f in sorted((d/b/'pages').glob('*.gz')):
  page=json.load(gzip.open(f));src=next(iter(page['documents'].values()))['original_lang']
  for k,a in page['alignments'].items():
   if not k.startswith(src):k='-'.join(k.split('-')[::-1]);a=reverse(a)
   req=r.source_request(edition(a['src']));t=edition(a['tgt'])
   focus=passage_candidates(req,t)
   if focus:
    pairs=[(f'p{p.par_id+1}s{s.sent_id+1}',s.source,z.target) for p,q in zip(req.paragraphs,t.paragraphs) for s,z in zip(p.sentences,q.sentences)]
    found.append([b,int(f.name.split('.')[0]),k,sorted(focus),[row for row in pairs if row[0] in focus]])
 return found
with mp.get_context('fork').Pool(5) as pool:
 data=sum(pool.map(run,sorted(pins),chunksize=1),[])
 Path('extra.json').write_text(json.dumps(data,ensure_ascii=False));print(len(data))
