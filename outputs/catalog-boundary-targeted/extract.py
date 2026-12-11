from sweep import *
D=Path(__file__).resolve().parent
def pos(a,e,offset):
    n=0
    for i in a['parToWordIds'][str(e['par'])]:
        if n==offset:return i
        n+=len(flat(a['words'][i]))
    raise ValueError(e)
def span(p,idx):
    return ''.join(p['words'][i]+p['spaces'][i] for i in idx).strip()
def main():
    stack={(r['book'],r['page']):r for line in gzip.open(out/'supplement.jsonl.gz','rt') if (r:=json.loads(line))}
    events=[e for e in read(out/'decisions.json') if e['decision'] not in {'join','split'}]
    groups=defaultdict(list)
    for k,e in enumerate(events):groups[e['book'],e['page']].append(k)
    books={b['id']:b for b in read(BASE/'release-selection.json')}
    with gzip.open(D/'baseline.jsonl.gz','wt') as f,connect() as db:
        for (slug,page),ks in groups.items():
            b=books[slug];src=b['source'];docs=read(BASE/'receipts'/(slug+'.json'))['documents']
            pages=[n for p in read(Path(b['bundle'])/'layout.json')['pages'] for n in (p['catalog_pages'] or [None])]
            n=pages.index(page)+1
            rows=db.execute('select v.src_lang,v.tgt_lang,v.alignment_data,v.translated_text from page_translations v join document_pages p on p.id=v.document_page_id where p.document_id=any(%s) and p.page_number=%s',(list(docs.values()),n)).fetchall()
            pairs={t:a for s,t,a,txt in rows if s==src}
            if r:=stack.get((slug,page)):
                for t,v in r['pairs'].items():
                    assert digest(pairs[t])==v['before'];pairs[t]=v['payload']
            f.write(dump(dict(book=slug,page=page,reader_page=n,source=src,pairs=pairs,texts={t:txt for _,t,_,txt in rows},ks=ks))+'\n')
    (D/'events.json').write_text(dump(events))
if __name__=='__main__':main()
