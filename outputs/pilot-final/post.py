from audit import *
from catalog_translation_validation import passage_candidates
from api.services.catalog_bucket import read_page
from concurrent.futures import ThreadPoolExecutor
root=Path('repairs')
def check_page(t):
 b,n,k=t['book'],t['page'],t['pair'];x,y=k.split('-')
 def decode(path):
  blob=path.read_bytes();q=read_page(blob,b,int(path.name.split(".")[0]),x,y)['alignment']
  return r.source_request(edition(q['src'])),edition(q['tgt'])
 before=d/t['path'];after=root/t['path']
 assert p.digest(before.read_bytes())==t['base'] and p.digest(after.read_bytes())==t['sha256']
 old,new=map(decode,[before,after])
 assert old[0]==new[0]
 nxt=d/b/'pages'/f'{n+1:05}.json.gz';context=''
 if nxt.exists() and any(json.load(gzip.open(nxt))["alignments"].values()):context=decode(nxt)[0].paragraphs[0].sentences[0].source
 report={'page':t['path'],'before':sorted(passage_candidates(*old)),'after':sorted(passage_candidates(*new))}
 report['findings']=r.acceptance_errors(*new,x,y,context)
 print(b,n,report,flush=True)
 return report
with ThreadPoolExecutor(5) as pool:
 previous={row["page"]:row for row in load(Path("post.json"))}
 a=list(pool.map(check_page,load(root/"overlay.json")))
 Path('post.json').write_text(json.dumps(a,ensure_ascii=False))
