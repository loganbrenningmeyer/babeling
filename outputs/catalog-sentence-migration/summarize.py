from collections import Counter,defaultdict
from pathlib import Path
import csv,gzip,json
out=Path(__file__).resolve().parent
read=lambda name:json.loads((out/name).read_bytes())
manifest=read('candidate/manifest.json')
api=read('reader-results.json')
db=read('package-db-verification.json')
with gzip.open(out/'final-overrides.json.gz','rt') as f:over=json.load(f)
langs=defaultdict(Counter);original=defaultdict(Counter); totals=Counter()
for f in out.glob('*.audit.json'):
    r=json.loads(f.read_bytes());original[r['source']].update(r['counts']);totals.update(r['counts'])
    for lang,n in r['targets'].items():langs[lang]['affected']+=n
for k,r in over.items():
    kind='revised_passages' if r.get('rewritten') else 'punctuation_only' if r.get('punctuation_slots') else 'word_links_only'
    langs[k.split('/')[-1]][kind]+=1
for row in langs.values():row['ownership_only']=row['affected']-sum(row[k] for k in ('revised_passages','punctuation_only','word_links_only'))
sc=Counter()
for row in csv.DictReader((out/'boundary-controls.tsv').open(),delimiter='\t'):
    sc[row['splitter']]+=int(row['exact'])
checked=sum(sum(r['checked'].values()) for r in db)
assert checked==35488 and len(api['directions'])==400 and api['bookmark'] and api['saved_word_snapshot'] and api['personal_override']
assert len(read('final-db-checks.json'))==50 and read('post-review.json')['warnings']==[]
p=sum(b['counts'].get('pages',0)>0 for b in manifest['books'])
summary=dict(checked_source_pages=12955,checked_books=50,changed_books=p,removed_source_boundaries=totals['joins'],**manifest['counts'],
    by_original=original,by_target=langs,checked_directional_rows=checked,reader_directions=400,reader_sample_migrated=sum(r['changed'] for r in api['directions']),
    target_uploader_calls=0,modal_calls=0,local_sparse_investigations=24,rewritten_sentence_slots=sum(len(r.get('rewritten',[])) for r in over.values()),qualified_ellipsis_slots=len(read('punctuation-receipts.json')),
    boundary_controls=dict(cases=32,baseline=sc['Previous'],patched=sc['Repaired']),archive_sha256=(out/'candidate.tar.sha256').read_text().split()[0])
(out/'summary.json').write_text(json.dumps(summary,indent=2))
print('Changed books:',p,'checked reader directions:',len(api['directions']))
