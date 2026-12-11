"""Rehearse the published EPUB formatting contract for representative migrated pages."""
import os
from pathlib import Path
from database import BASE,OUT,read,connect,dump
from catalog_epub_display import attach_display,expected_pages
from psycopg.types.json import Json
wanted={'candide':{15},'faust':{89,124},'cyrano-de-bergerac':{50,75,81},'i-promessi-sposi':{170},'the-importance-of-being-earnest':set()}
checks=[]
def run():
    for entry in read(BASE/'release-selection.json'):
        slug=entry['id']
        if slug not in wanted:continue
        if not wanted[slug]:
            import gzip,json
            with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as f:wanted[slug]={json.loads(next(f))['page']}
        bundle,layout,m=attach_display(entry)
        numbers=[n for p in layout['pages'] for n in (p['catalog_pages'] or [None])]
        docs=read(BASE/'receipts'/(slug+'.json'))['documents']
        with connect() as db:
            for lang,doc in docs.items():
                for i,(_,blocks) in enumerate(expected_pages(bundle,layout,entry['source'],lang),1):
                    n=numbers[i-1]
                    if n not in wanted[slug]:continue
                    actual=db.execute("select b.id,b.text from document_page_blocks b join document_pages p on p.id=b.document_page_id where p.document_id=%s and p.page_number=%s and b.block_type='text' order by b.block_index",(doc,i)).fetchall()
                    for (idx,txt),block in zip(actual,(q for q in blocks if q['type']=='text'),strict=True):
                        display=block.get('display')
                        if lang==entry['source']:
                            assert block['text']==txt
                        else:
                            assert not (display or {}).get('runs')
                        db.execute('update document_page_blocks set display=%s where id=%s',(Json(display) if display else None,idx))
                    checks.append(dict(book=slug,page=n,lang=lang,blocks=len(actual)))
    (OUT/'display-results.json').write_text(dump(checks))
if __name__=='__main__':run()
