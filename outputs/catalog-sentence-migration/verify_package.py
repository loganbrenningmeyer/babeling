"""Compare every exported direction and translated text to the final restored reader database."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import gzip,hashlib,json
from database import OUT,BASE,connect,read,dump,reverse,text

def verify(b):
    slug=b['book'];dest=OUT/'candidate'/b['file']
    assert hashlib.sha256(dest.read_bytes()).hexdigest()==b['sha256']
    docs=read(BASE/'receipts'/(slug+'.json'))['documents']
    counts=Counter()
    def check(batch,db):
        if not batch:return
        rows=db.execute('select p.page_number,v.src_lang,v.tgt_lang,v.translated_text,v.alignment_data from document_pages p join page_translations v on v.document_page_id=p.id where p.document_id=any(%s) and p.page_number=any(%s)',(list(docs.values()),list(batch))).fetchall()
        assert len(rows)==8*len(batch)
        for n,a,t,txt,actual in rows:
            r=batch[n];src=r['source'];other=t if a==src else a
            direct=r['pairs'][other]['payload']
            assert actual==(direct if a==src else reverse(direct)),(slug,n,a,t,'payload')
            assert text(r['editions'][t])==txt,(slug,n,t,'text')
            counts[a+'-'+t]+=1
    with connect() as db,gzip.open(dest,'rt') as f:
        db.execute('set transaction read only')
        batch={}
        for line in f:
            r=json.loads(line);batch[r['reader_page']]=r
            if len(batch)==16:check(batch,db);batch={}
        check(batch,db)
    return dict(book=slug,checked=dict(counts))
if __name__=='__main__':
    manifest=read(OUT/'candidate'/'manifest.json')
    with ProcessPoolExecutor(4) as workers:
        data=list(workers.map(verify,sorted(manifest['books'],key=lambda b:-b['counts'].get('pairs',0))))
    assert sum(sum(r['checked'].values()) for r in data)==35488
    (OUT/'package-db-verification.json').write_text(dump(data))
    print('All 35,488 directional records match the exported translations and payloads')
