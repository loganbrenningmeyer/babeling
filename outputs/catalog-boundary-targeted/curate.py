"""Keep inspected lexical correspondences from the model proposals and document exceptions."""
from target import *

ACCEPTED="""3 5 7 9-18 20 22 27 31-33 40-41 46-47 50 56-58 60 64-65 70-71 76-82 85-86 88-89 92 97-99 101-104 106-107 110-115 117-119 121 124-125 127 131-132 134-135 138 150-151 154-155 158-160 162 164 166 170-173 181 183-186 188-194 196-206 207-208 211-215 217-218 220-226 228 230-231 234-236 238-253 254-256 258-264 266 268-269 278 280-282 285-286 288-289 293-294 298-299 302-303 308 311 314 319 328 331 335-337 342-344 349-351 353-356 358 361-362 363-364 366-369 379-380 390-391 393 399-402 406-407 412-414 416"""
def indices():
    out=set()
    for group in ACCEPTED.split():
        a,_,b=group.partition('-');out.update(range(int(a),int(b or a)+1))
    return out
def main():
    from review_links import edges as edge_set
    review=read(D/'review-links.json');keep=indices();assert max(keep)<len(review)
    base={(r['book'],r['page']):r for l in gzip.open(D/'baseline.jsonl.gz','rt') if (r:=json.loads(l))}
    decisions=[];stats=Counter();new_sparse=[]
    with gzip.open(D/'curated.jsonl.gz','wt') as f:
        for line in gzip.open(D/'targeted.jsonl.gz','rt'):
            r=json.loads(line);slug,n=r['book'],r['page'];old=base[slug,n]
            for t,pair in r['pairs'].items():
                a=pair['payload'];edges=edge_set(a);s,p=a['src'],a['tgt']
                for ix,(b,pg,l,i,j,u,v) in enumerate(review):
                    if (b,pg,l)!=(slug,n,t):continue
                    assert (i,j) in edges and (s['words'][i],p['words'][j])==(u,v)
                    if ix not in keep:edges.remove((i,j))
                    else:stats['accepted_model_links']+=1
                def add(i,j):
                    assert s['sentIds'][i]==p['sentIds'][j]
                    if (i,j) not in edges:stats['reviewed_links']+=1
                    edges.add((i,j))
                if slug=='tradiciones-peruanas' and n==62 and t=='en':
                    assert s['words'][210]=='Quia' and p['words'][253:258]==['Not','a','bit','of','it']
                    for j in range(253,258):add(210,j)
                if 0 in r['ks'] and t=='it':
                    for k,j,word,target in [(1,2,'torcida','ritorta'),(2,1,'soga','corda')]:
                        i=review[k][3];z=review[j][4];assert s['words'][i]==word and p['words'][z]==target;add(i,z)
                if 35 in r['ks'] and t=='es':
                    j=p['words'].index('prosiguió');sid=p['sentIds'][j];i=next(v for v in s['sentToWordIds'][str(sid)] if s['words'][v]=='reprit');add(i,j)
                a['align']=maps(edges);pair['after']=digest(a)
                orig=old['pairs'][t]
                shift={i+k:j+k for i,j,c in SequenceMatcher(None,orig['tgt']['words'],p['words'],autojunk=False).get_matching_blocks() for k in range(c)}
                extra=sparse(a)-{(side,i if side=='src' else shift.get(i)) for side,i in sparse(orig)}
                if extra:new_sparse.append([slug,n,t,sorted(extra)])
                ed={r['source']:rebuild(s,starts(s),old['texts'][r['source']],{},r['source'])[1],t:rebuild(p,starts(p),pair['text'],{},t)[1]}
                for x,y,v in [(r['source'],t,a),(t,r['source'],reverse(a))]:
                    for payload in [v,saved_reader_alignment(v,x,y)]:
                        assert structurally_valid(AlignResponse.model_validate(payload),pair_request(ed,(x,y)))
            f.write(dump(r)+'\n')
    print(dict(stats),new_sparse)
    (D/'curation.json').write_text(dump(dict(stats=stats,remaining_sparse=new_sparse)))
if __name__=='__main__':main()
