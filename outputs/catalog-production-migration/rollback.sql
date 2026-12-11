begin;select pg_advisory_xact_lock(hashtextextended('babeling-catalog-publication',0));
    do $$ begin if not coalesce((select count(*)=200 from catalog_editions e join sentence_1908dd1c80e6.docmap m on e.document_id=m.newid join catalog_books b using(book_id) where b.catalog_release='1908dd1c80e6864202aca1e4538fc350eb3e8e573b13134818fffe7c08fa9b06'),false) then raise exception 'release verification failed: %','select count(*)=200 from catalog_editions e j'; end if; end $$;

    insert into catalog_previous_editions(document_id,book_id,lang) select newid,book,lang from sentence_1908dd1c80e6.docmap on conflict(document_id) do nothing;
    update catalog_editions e set document_id=m.oldid from sentence_1908dd1c80e6.docmap m where (e.book_id,e.lang,e.document_id)=(m.book,m.lang,m.newid);
    update catalog_books set catalog_release='432c0c6517502314c9aef2383cc3e2d1985828b3857dfa81d08a94d61a084b2c' where book_id in (select book from sentence_1908dd1c80e6.done);
    delete from catalog_previous_editions h using sentence_1908dd1c80e6.docmap m where h.document_id=m.oldid and not exists(select 1 from sentence_1908dd1c80e6.previously_historical p where p.document_id=h.document_id);
    commit;