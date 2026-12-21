import sys
"""Test challenge rules on previously accepted items outside the development set."""
from .enrich_challenge import ROOT, OUT, cases, readonly, evaluate, ThreadPoolExecutor, json, random

if __name__=="__main__":
    groups=cases()
    db=readonly(ROOT/"live-pilot-v2/pilot.sqlite")
    excluded={uid for group in groups.values() for uid,_,_ in group}
    for l,t in groups:
        rows=db.execute("""select s.id,spelling,pos,ref,s.gloss,example,d.gloss
         from draft d join seed s using(id) where verdict='accepted' and lang=? and target=?
         order by s.id""",(l,t))
        records=[(uid,"audit",row) for uid,*row in rows if uid not in excluded]
        groups[l,t]=random.Random(l+t).sample(records, min(len(records),6))
    with ThreadPoolExecutor(4) as pool:
        data=list(pool.map(evaluate,groups.items()))
    (OUT/("audit-first.json" if "--review-a" in sys.argv else "audit.json")).write_text(json.dumps(data,ensure_ascii=False,indent=2))
