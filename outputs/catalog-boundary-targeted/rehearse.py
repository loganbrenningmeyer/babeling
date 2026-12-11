"""Replay supplements on the gated private restore and test the actual preview route."""
from extract import *
from database import replace_text
from reader_test import engine, Session, app, get_db, get_current_clerk_user_id, TestClient
from sqlalchemy import text as sql
import hashlib
from uuid import uuid4

def source_cuts(p,pid):
    ids=p['parToWordIds'][str(pid)];off=0;result=set()
    for i in ids:
        if off and p['sentIds'][i]!=p['sentIds'][i-1]:result.add(off)
        off+=len(flat(p['words'][i]))
    return result
def main():
    files=[out/'supplement.jsonl.gz',D/'curated.jsonl.gz',D/'citation.jsonl.gz']
    manifest=read(out/'manifest.json');sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    assert sha(files[0])==manifest['supplement_sha256']
    assert sha(out.parent/'catalog-sentence-migration/candidate/manifest.json')==manifest['parent_manifest_sha256']
    orig=read(out/'decisions.json');events=read(D/'events.json');counts=Counter();examples={};affected=set()
    with engine.connect() as conn:
        tx=conn.begin();db=conn.connection.driver_connection
        def dep():
            with Session(bind=conn,join_transaction_mode='create_savepoint') as ses:yield ses
        app.dependency_overrides[get_db]=dep
        client=TestClient(app)
        for path in files:
            for line in gzip.open(path,'rt'):
                r=json.loads(line);slug,src,n=r['book'],r['source'],r['reader_page']
                docs=read(BASE/'receipts'/(slug+'.json'))['documents']
                for t,pair in r['pairs'].items():
                    for s,z in [(src,t),(t,src)]:
                        idx,pid,old,txt=db.execute('select v.id,p.id,v.alignment_data,v.translated_text from page_translations v join document_pages p on p.id=v.document_page_id where p.document_id=%s and p.page_number=%s and v.tgt_lang=%s',(docs[s],n,z)).fetchone()
                        assert digest(old)==pair['before' if s==src else 'before_reverse']
                        assert digest(txt)==pair[('before_text' if 'text' in pair else 'target_text') if s==src else 'source_text']
                        direct=pair['payload'];assert digest(direct)==pair['after']
                        payload=direct if s==src else reverse(direct)
                        newtxt=pair.get('text',txt) if s==src else txt
                        if newtxt!=txt:
                            replace_text(db,docs[z],n,txt,newtxt,newtxt.split('\n\n'));counts['text_edits']+=1
                        got=db.execute('update page_translations set alignment_data=%s,translated_text=%s where id=%s returning alignment_data,translated_text',(Jsonb(payload),newtxt,idx)).fetchone()
                        assert got==(payload,newtxt)
                        counts[path.name]+=1
                        if path!=files[0]:examples[slug,s,z]=(pid,idx,newtxt,payload,docs[s],n)
                    if path==files[1]:
                        for k in r['ks']:
                            e=events[k];cc=source_cuts(direct['src'],e['par'])
                            assert all(v in cc for v in e['wanted']) and all(v not in cc for v in e['cuts'] if v not in e['wanted']),(k,t)
                            affected.add(k)
        assert affected==set(range(86))
        # Reread the combined state for every audited site, including prior repairs on overlapping pages.
        for e in orig:
            docs=read(BASE/'receipts'/(e['book']+'.json'))['documents']
            # Reader page numbers can differ from physical catalog page IDs.
            if 'lookup' not in locals():
                lookup={(r['book'],r['page']):r['reader_page'] for path in files for line in gzip.open(path,'rt') if (r:=json.loads(line))}
            n=lookup[e['book'],e['page']];src=e['kind'][:2]
            rows=db.execute('select v.alignment_data from page_translations v join document_pages p on p.id=v.document_page_id where p.document_id=%s and p.page_number=%s',(docs[src],n)).fetchall()
            assert len(rows)==4
            for (a,) in rows:
                cuts=source_cuts(a['src'],e['par']);assert all(x in cuts for x in e['wanted']) and not (set(e['cuts'])-set(e['wanted']))&cuts
            counts['verified_sites']+=1
        db.execute('create schema catalog_payload')
        db.execute('create table catalog_payload.page_translations(id bigint primary key,src_lang text,tgt_lang text,translated_text text,alignment_data jsonb)')
        for (slug,s,t),(pid,idx,txt,payload,doc,n) in examples.items():
            user='offline-targeted-'+uuid4().hex;app.dependency_overrides[get_current_clerk_user_id]=lambda:user
            assert client.post(f'/catalog/{slug}/open',json=dict(reading=s,reference=t)).json()['documentId']==doc
            assert client.get(f'/documents/{doc}',params=dict(page_number=n)).json()['pages'][0]['id']==pid
            db.execute('insert into catalog_payload.page_translations select id,src_lang,tgt_lang,translated_text,alignment_data from page_translations where id=%s',(idx,))
            db.execute("update page_translations set alignment_data='{}',catalog_payload_id=id where id=%s",(idx,))
            view=client.get('/page_translations',params=dict(document_page_id=pid,src_lang=s,tgt_lang=t)).json()['page_translation']
            assert view['translated_text']==txt and view['alignment_data']==json.loads(json.dumps(saved_reader_alignment(payload,s,t)))
            counts['reader_canaries']+=1
        tx.rollback()
    result=dict(files={path.name:sha(path) for path in files},parent_manifest_sha256=manifest['parent_manifest_sha256'],verified=counts)
    (D/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');print(result)
if __name__=='__main__':main()
