"""Verify the post-review patch against the first rehearsal and read the final values back."""
from collections import Counter
import gzip,json
from database import OUT,BASE,read,dump,digest,reverse,connect,text,replace_text,paragraphs
from psycopg.types.json import Jsonb

def finish():
    with gzip.open(OUT/'final-overrides.json.gz','rt') as f:final=json.load(f)
    prior=read(OUT/'exceptions-final.json')
    report={}
    for b in read(BASE/'release-selection.json'):
        slug,src=b['id'],b['source']
        docs=read(BASE/'receipts'/(slug+'.json'))['documents']
        with connect() as db:
            if not db.execute('select 1 from sentence_rehearsal_receipts where book=%s',(slug,)).fetchone():
                if '--available' in __import__('sys').argv:continue
                raise ValueError(f'Base rehearsal incomplete for {slug}')
            measures=Counter()
            with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as f:
                for line in f:
                    r=json.loads(line);n=r['reader_page']
                    for t in b['targets']:
                        k=f"{slug}/{r['page']}/{t}"
                        if k not in final:continue
                        new=final[k];base=prior.get(k)
                        expected=digest(base['payload']) if base else r['pairs'][t]['after']
                        before=text(base['edition'] if base else r['editions'][t])
                        after=text(new['edition'])
                        for a,z in [(src,t),(t,src)]:
                            v=db.execute('select v.id,v.alignment_data,v.translated_text from page_translations v join document_pages p on p.id=v.document_page_id where p.document_id=%s and p.page_number=%s and v.tgt_lang=%s',(docs[a],n,z)).fetchone()
                            raw=v[1] if a==src else reverse(v[1])
                            payload=new['payload'] if a==src else reverse(new['payload'])
                            want=after if a==src else text(r['editions'][src])
                            if digest(raw)==digest(new['payload']) and v[2]==want:continue
                            assert digest(raw)==expected and v[2]==(before if a==src else want),k
                            got=db.execute('update page_translations set alignment_data=%s,translated_text=%s where id=%s returning alignment_data,translated_text',(Jsonb(payload),want,v[0])).fetchone()
                            assert got==(payload,want)
                        if before!=after:replace_text(db,docs[t],n,before,after,paragraphs(new['edition']))
                        measures['final_exception_pairs']+=1
            report[slug]=dict(measures)
    if len(report)==50:
        (OUT/'final-db-checks.json').write_text(dump(report))
    print('Finalized',len(report),'books',flush=True)
if __name__=='__main__':finish()
