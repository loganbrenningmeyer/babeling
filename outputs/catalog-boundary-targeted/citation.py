from target import *
from database import connect
def main():
    slug='i-promessi-sposi';page=968
    parent=next(r for line in gzip.open(out/'supplement.jsonl.gz','rt') if (r:=json.loads(line))['book']==slug and r['page']==page)
    n=parent['reader_page'];src='it';t='fr';a=parent['pairs'][t]['payload']
    docs=read(BASE/'receipts'/(slug+'.json'))['documents']
    with connect() as db:
        def text(s,t):
            return db.execute('select v.translated_text from page_translations v join document_pages p on p.id=v.document_page_id where p.document_id=%s and p.page_number=%s and v.tgt_lang=%s',(docs[s],n,t)).fetchone()[0]
        rec=dict(book=slug,page=page,reader_page=n,source=src,ks=[],pairs={})
        for t,v in parent['pairs'].items():
            a=v['payload'];stext=text(t,src);txt=text(src,t)
            def bounds(side):
                p=a[side];assert p['words'][p['sentToWordIds']['1'][0]] in {'III','III.'}
                return starts(p)-{p['sentToWordIds']['1'][0]}
            sp,se,_,_=rebuild(a['src'],bounds('src'),stext,{},src)
            tp,te,tm,newtxt=rebuild(a['tgt'],bounds('tgt'),txt,{0:('capitaine, III','chapitre III')} if t=='fr' else {},t)
            edges={(i,tm[j]) for i,j in links(a) if j in tm}
            if t=='fr':
                s=next(i for i,w in enumerate(sp['words']) if w.lower().rstrip('.')=='cap')
                j=tp['words'].index('chapitre');assert sp['sentIds'][s]==tp['sentIds'][j]
                edges.add((s,j))
            new={**a,'src':sp,'tgt':tp,'align':maps(edges)};ed={src:se,t:te}
            for x,y,p in [(src,t,new),(t,src,reverse(new))]:
                assert structurally_valid(AlignResponse.model_validate(p),pair_request(ed,(x,y)))
            rec['pairs'][t]=dict(before=digest(a),before_reverse=digest(reverse(a)),after=digest(new),before_text=digest(txt),source_text=digest(stext),text=newtxt,payload=new)
    with gzip.open(D/'citation.jsonl.gz','wt') as f:f.write(dump(rec)+'\n')
if __name__=='__main__':main()
