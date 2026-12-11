"""Apply and reread the candidate in an isolated restore. Accept only this local socket."""
from collections import Counter
from pathlib import Path
import gzip,json
import psycopg
from psycopg.types.json import Jsonb
from build import OUT,BASE,read,pane,reverse,digest,dump
from api.services.aligner import saved_reader_alignment

def connect():
    socket=Path((OUT/'socket-path').read_text().strip())
    assert socket.parent==Path('/tmp') and socket.name.startswith('babeling-sentence-migration.')
    return psycopg.connect(host=str(socket),port=55459,dbname='sentence_rehearsal')

def paragraphs(e):
    return [' '.join(s['target'] for s in p['sentences']) for p in e['paragraphs']]

def text(e):return '\n\n'.join(paragraphs(e))

def replace_text(db, doc, n, old, new, new_pars):
    p,orig=db.execute('select id,src_text from document_pages where document_id=%s and page_number=%s',(doc,n)).fetchone()
    assert orig in (old,new)
    blocks=db.execute("select id,text from document_page_blocks where document_page_id=%s and block_type='text' order by block_index",(p,)).fetchall()
    assert [s for _,s in blocks]==orig.split('\n\n') or '\n\n'.join(s for _,s in blocks)==orig
    assert len(blocks)==len(new_pars)
    for (idx,s),value in zip(blocks,new_pars):
        if s!=value:db.execute('update document_page_blocks set text=%s where id=%s',(value,idx))
    db.execute('update document_pages set src_text=%s where id=%s',(new,p))
    db.execute("update documents set src_text=(select string_agg(src_text,E'\\n\\n' order by page_number) filter(where src_text<>'') from document_pages where document_id=%s) where id=%s",(doc,doc))

def headings():
    with connect() as db:
        db.execute('create table if not exists sentence_rehearsal_receipts(book text primary key, result jsonb not null)')
        if db.execute("select 1 from sentence_rehearsal_receipts where book='__headings__'").fetchone():return
        for e in read(Path('work/catalog-heading-corrections/replacements.json')):
            docs=read(BASE/'receipts'/(e['book']+'.json'))['documents']
            t,s,n=e['lang'],e['source_lang'],e['page']
            blocks=db.execute("select b.text from document_page_blocks b join document_pages p on p.id=b.document_page_id where p.document_id=%s and p.page_number=%s and b.block_type='text' order by b.block_index",(docs[t],n)).fetchall()
            vals=[r[0] for r in blocks];assert vals[e['par']]==e['old_par']
            vals[e['par']]=e['new_par']
            replace_text(db,docs[t],n,e['old_text'],e['new_text'],vals)
            for a,b,old,new,txt in [(s,t,e['old_alignment'],e['alignment'],e['new_text']),(t,s,reverse(e['old_alignment']),reverse(e['alignment']),e['source_text'])]:
                changed=db.execute('update page_translations v set alignment_data=%s,translated_text=%s from document_pages p where v.document_page_id=p.id and p.document_id=%s and p.page_number=%s and v.tgt_lang=%s and v.alignment_data=%s',(Jsonb(new),txt,docs[a],n,b,Jsonb(old))).rowcount
                assert changed==1,(e['book'],n,t)
        db.execute("insert into sentence_rehearsal_receipts values('__headings__','{}')")

def apply(book):
    slug=book['id'];src=book['source']
    docs=read(BASE/'receipts'/(slug+'.json'))['documents']
    with connect() as db:
        if row:=db.execute('select result from sentence_rehearsal_receipts where book=%s',(slug,)).fetchone():return row[0]
        with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as f:recs={r['reader_page']:r for line in f if (r:=json.loads(line))}
        counts=Counter()
        db.execute('create temp table updates(id bigint primary key, payload jsonb, txt text) on commit drop')
        # Small ranges bound RAM for long books.
        keys=sorted(recs)
        overrides=read(OUT/'exceptions-final.json') if (OUT/'exceptions-final.json').exists() else {}
        for start in range(0,len(keys),16):
            batch=keys[start:start+16]
            rows=db.execute('select v.id,p.page_number,v.src_lang,v.tgt_lang,v.alignment_data,v.translated_text from page_translations v join document_pages p on p.id=v.document_page_id where p.document_id=any(%s) and p.page_number=any(%s)',(list(docs.values()),batch)).fetchall()
            assert len(rows)==8*len(batch)
            values=[]
            for idx,n,a,b,old,oldtext in rows:
                r=recs[n];target=b if a==src else a
                direct=old if a==src else reverse(old)
                pair=r['pairs'][target]
                assert digest(direct)==pair['baseline'],(slug,n,a,b,'baseline')
                assert oldtext==text(r['editions'][b]),(slug,n,a,b,'text drift')
                mapping=[]
                for p in r['groups']:
                    for g in p:mapping.extend([(mapping[-1]+1) if mapping else 0]*len(g))
                new={**direct,**{k:pane(direct[k],mapping) for k in ('src','tgt')}}
                assert digest(new)==pair['after']
                key=f"{slug}/{r['page']}/{target}"
                patch=overrides.get(key)
                newtext=oldtext
                if patch:
                    assert patch['before']==pair['after']
                    new=patch['payload']
                    if b==target:newtext=text(patch['edition'])
                if a!=src:new=reverse(new)
                if not patch:
                    prior=saved_reader_alignment(old,a,b)
                    current=saved_reader_alignment(new,a,b)
                    assert digest(prior['align'])==digest(current['align']),(slug,n,a,b,'reader link change')
                values.append((idx,Jsonb(new),newtext))
                counts[a+'-'+b]+=1
            with db.cursor().copy('copy updates from stdin') as cp:
                for row in values:cp.write_row(row)
        total=sum(counts.values())
        changed=db.execute('update page_translations v set alignment_data=u.payload, translated_text=u.txt from updates u where v.id=u.id').rowcount
        assert total==changed
        for n,r in recs.items():
            for t in book['targets']:
                key=f"{slug}/{r['page']}/{t}"
                if key in overrides:
                    ed=overrides[key]['edition']
                    oldtext=text(r['editions'][t])
                    if oldtext!=text(ed):replace_text(db,docs[t],n,oldtext,text(ed),paragraphs(ed))
        assert db.execute('select count(*) from updates u join page_translations v using(id) where v.alignment_data=u.payload and v.translated_text=u.txt').fetchone()==(total,)
        db.execute('insert into sentence_rehearsal_receipts values(%s,%s)',(slug,Jsonb(dict(counts))))
        return dict(counts)

if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    import sys
    headings()
    rows=read(BASE/'release-selection.json')
    if '--base' in sys.argv:
        # Delay the books with scoped overrides until their reviewed files exist.
        flagged={r['book'] for r in read(OUT/'triage.json') if r['kind']!='duplicate'}
        rows=[r for r in rows if r['id'] not in flagged]
    else:
        assert (OUT/'exceptions-final.json').is_file()
        if '--exceptions' in sys.argv:
            flagged={r['book'] for r in read(OUT/'triage.json') if r['kind']!='duplicate'}
            rows=[r for r in rows if r['id'] in flagged]
    with ProcessPoolExecutor(3) as pool:
        for b,res in zip(rows,pool.map(apply,rows)):print(b['id'],sum(res.values()),flush=True)
