"""Verify the serialized supplement against its parent restore, then roll back."""
import gzip
import hashlib
import json
from pathlib import Path
from collections import defaultdict
from psycopg.types.json import Jsonb
from build import BASE, digest, read, reverse
from database import connect

root=Path(__file__).resolve().parent
manifest=read(root/'manifest.json')
archive=root/'supplement.jsonl.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest()==manifest['supplement_sha256']
assert hashlib.sha256((root.parent/'catalog-sentence-migration/candidate/manifest.json').read_bytes()).hexdigest()==manifest['parent_manifest_sha256']
def boundaries(pane):
    cuts=set()
    for pid,indices in pane['parToWordIds'].items():
        offset=0
        for i in indices:
            if offset and pane['sentIds'][i-1]!=pane['sentIds'][i]:
                cuts.add((int(pid),offset))
            offset+=len(''.join(pane['words'][i].split()))
    return cuts

wanted=defaultdict(lambda: {'join':set(),'split':set()})
for event in read(root/'decisions.json'):
    action=event['decision']
    if action in {'join','split'}:
        offset=(event['cuts'] if action=='join' else event['wanted'])[0]
        wanted[event['book'],event['page']][action].add((event['par'],offset))
seen=set()
with connect() as db,gzip.open(archive,'rt') as records:
    for line in records:
        record=json.loads(line)
        slug,src,n=record['book'],record['source'],record['reader_page']
        docs=read(BASE/'receipts'/(slug+'.json'))['documents']
        rows=db.execute('select v.id,v.src_lang,v.tgt_lang,v.alignment_data,v.translated_text from page_translations v join document_pages p on p.id=v.document_page_id where p.document_id=any(%s) and p.page_number=%s',(list(docs.values()),n)).fetchall()
        assert len(rows)==8
        for idx,s,t,old,txt in rows:
            assert idx not in seen
            seen.add(idx)
            pair=record['pairs'][t if s==src else s]
            expected=pair['payload'] if s==src else reverse(pair['payload'])
            assert digest(pair['payload'])==pair['after']
            assert digest(old)==pair['before' if s==src else 'before_reverse']
            if s==src:
                before=boundaries(old['src'])
                after=boundaries(expected['src'])
                intended=wanted[slug,record['page']]
                assert before-after==intended['join'] and after-before==intended['split']
            assert expected['align']==old['align']
            for side in ('src','tgt'):
                for field in ('words','spaces','parIds','parToWordIds'):
                    assert expected[side][field]==old[side][field]
            assert digest(txt)==pair['target_text' if s==src else 'source_text']
            returned=db.execute('update page_translations set alignment_data=%s where id=%s and alignment_data=%s returning alignment_data,translated_text',(Jsonb(expected),idx,Jsonb(old))).fetchone()
            assert returned==(expected,txt)
    assert len(seen)==manifest['directional_database_checks']
    db.rollback()
print(f'Verified {len(seen)} archived directional updates against the isolated parent. Rehearsal rolled back.')
