"""Exercise current reader routes, including catalog-payload lookup, bookmark and private replacement."""
import os,gzip,json
from uuid import uuid4
from pathlib import Path
from database import BASE,OUT,read,dump,digest,reverse
sock=Path((OUT/'socket-path').read_text().strip())
assert sock.parent==Path('/tmp') and sock.name.startswith('babeling-sentence-migration.')
os.environ.update(DATABASE_URL=f'postgresql+psycopg:///sentence_rehearsal?host={sock}&port=55459',CLERK_ISSUER='http://offline.invalid',CLERK_JWKS_URL='http://offline.invalid',CORS_ORIGINS='http://localhost')
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy import text
from api.main import app
from api.database.db import engine,get_db
from api.database.auth import get_current_clerk_user_id
from api.services.aligner import saved_reader_alignment

def run():
    results=[]
    client=TestClient(app)
    with engine.connect() as conn:
        tx=conn.begin()
        conn.execute(text('create schema catalog_payload'))
        conn.execute(text('create table catalog_payload.page_translations(id bigint primary key,src_lang text,tgt_lang text,translated_text text,alignment_data jsonb)'))
        def db():
            with Session(bind=conn,join_transaction_mode='create_savepoint') as s:yield s
        app.dependency_overrides[get_db]=db
        def ask(method,route,**kw):
            res=client.request(method,route,**kw)
            assert res.status_code==200,(method,route,res.status_code,res.text[:400])
            return res.json()
        books=read(BASE/'release-selection.json')
        assert len(ask('GET','/catalog'))==len(books)
        choices={'candide':15,'faust':89,'cyrano-de-bergerac':81,'i-promessi-sposi':170}
        for b in books:
            slug,src=b['id'],b['source']
            first=None;item=None
            with gzip.open(OUT/'candidate'/(slug+'.jsonl.gz'),'rt') as f:
                for line in f:
                    row=json.loads(line)
                    if first is None:first=row
                    if row['page']==choices.get(slug):item=row;break
                    if slug not in choices:break
            item=item or first
            docs=read(BASE/'receipts'/(slug+'.json'))['documents']
            for t in b['targets']:
                for a,z in ((src,t),(t,src)):
                    uid='offline-reader-'+uuid4().hex
                    app.dependency_overrides[get_current_clerk_user_id]=lambda:uid
                    owner=ask('POST',f'/catalog/{slug}/open',json=dict(reading=a,reference=z))
                    assert owner['documentId']==docs[a]
                    store=conn.execute(text('select p.page_number,p.id,v.id,v.translated_text,v.alignment_data from document_pages p join page_translations v on v.document_page_id=p.id where p.document_id=:doc and v.tgt_lang=:t and p.page_number>=:n order by p.page_number limit 1'),dict(doc=docs[a],t=z,n=item['reader_page'] if item else 1)).one()
                    n,pid,idx,target,raw=store
                    if item:
                        assert n==item['reader_page']
                        expected=item['pairs'][t]['payload']
                        assert raw==(expected if a==src else reverse(expected))
                    pg=ask('GET',f'/documents/{docs[a]}',params=dict(page_number=n))['pages'][0]
                    assert pg['id']==pid
                    # Simulate the production pointer/preview contract on the local socket.
                    conn.execute(text('insert into catalog_payload.page_translations select id,src_lang,tgt_lang,translated_text,alignment_data from page_translations where id=:i'),dict(i=idx))
                    conn.execute(text("update page_translations set alignment_data='{}',catalog_payload_id=id where id=:i"),dict(i=idx))
                    params=dict(document_page_id=pid,src_lang=a,tgt_lang=z)
                    view=ask('GET','/page_translations',params=params)['page_translation']
                    assert view['translated_text']==target and digest(view['alignment_data'])==digest(json.loads(json.dumps(saved_reader_alignment(raw,a,z))))
                    if slug=='candide' and a=='fr' and z=='en':
                        old=read(Path(b['bundle'])/'pages'/'00015'/'fr-en.json')
                        token=old['src']['words'].index('formaient')
                        links=old['align']['srcToTgt'][str(token)]
                        slices={}
                        texts={}
                        for scope,field,lookup in [('sentence','sentIds','sentToWordIds'),('paragraph','parIds','parToWordIds')]:
                            slices[scope]={}
                            for side,selected in [('src',[token]),('tgt',links)]:
                                pane=old[side]
                                indices=pane[lookup][str(pane[field][selected[0]])]
                                words=[pane['words'][i] for i in indices]
                                spaces=[pane['spaces'][i] for i in indices]
                                slices[scope][side]=dict(words=words,spaces=spaces,global_word_ids=indices,highlighted_local_word_ids=[indices.index(i) for i in selected])
                                texts[side+'_'+scope]=''.join(w+ws for w,ws in zip(words,spaces)).rstrip()
                        definition=dict(form='formaient',gloss='formed',lemma='former',pos_form=None,ipa_form=None,pos_lemma=None,ipa_lemma=None,
                            context_alignment=slices,document_id=docs[a],page_id=pid,word_id=token,sent_id=old['src']['sentIds'][token],par_id=old['src']['parIds'][token],**texts)
                        gi=ask('POST','/glossary_items',json=dict(src_lang=a,tgt_lang=z,definition=definition,usage=dict(explanation='offline fixture',examples=[])))['glossary_item_id']
                        assert view['alignment_data']['src']['words'][token]=='formaient'
                        assert view['alignment_data']['src']['sentIds'][token]==view['alignment_data']['src']['sentIds'][old['src']['words'].index('trompettes')]
                        assert ask('GET',f'/glossary_items/{gi}')['definition']==definition
                        ask('POST','/read_progress',json=dict(document_id=docs[a],tgt_lang=z,current_page_number=n))
                        opened=ask('POST',f'/catalog/{slug}/open',json=dict(reading=z,reference=a))
                        assert (opened['documentId'],opened['page'])==(docs[a],n)
                        conn.execute(text("""insert into reader_pages(progress_id,page_id,edition,translated_text,alignment_data)
                           select r.id,:p,'personal','offline personal fixture',CAST(:al as jsonb) from document_read_progress r
                           join app_users u on u.id=r.user_id where u.clerk_user_id=:uid and r.document_id=:doc and r.tgt_lang=:z
                           on conflict(progress_id,page_id) do update set translated_text=excluded.translated_text,alignment_data=excluded.alignment_data"""),dict(p=pid,al=dump(raw),uid=uid,doc=docs[a],z=z))
                        assert ask('GET','/page_translations',params=params)['page_translation']['translated_text']=='offline personal fixture'
                    results.append(dict(book=slug,source=a,target=z,page=n,changed=bool(item)))
            print(slug,len(results),flush=True)
        tx.rollback()
    assert len(results)==400
    (OUT/'reader-results.json').write_text(dump(dict(directions=results,bookmark=True,saved_word_snapshot=True,personal_override=True)))
if __name__=='__main__':run()
