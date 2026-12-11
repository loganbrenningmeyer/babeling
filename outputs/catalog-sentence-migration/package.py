"""Export self-contained forward payloads and preconditions. Reverse maps are exact inverses."""
from collections import Counter,defaultdict
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import gzip,json,hashlib
from build import OUT,BASE,INV,read,pane,reverse,dump,digest
from repair_catalog import structurally_valid,pair_request,TranslationResponsePayload as Edition
from api.schemas.align import AlignResponse
from api.services.aligner import saved_reader_alignment

PATCH=OUT/'candidate'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def pack(b):
    slug,src=b['id'],b['source']
    with gzip.open(OUT/'final-overrides.json.gz','rt') as f:
        changes={k:v for k,v in json.load(f).items() if k.startswith(slug+'/')}
    heads={(e['page'],e['lang']):e for e in read(Path('work/catalog-heading-corrections/replacements.json')) if e['book']==slug}
    audit=read(OUT/(slug+'.audit.json'))
    assert sha(OUT/(slug+'.jsonl.gz'))==audit['shard_sha256']
    counts=Counter(); dest=PATCH/(slug+'.jsonl.gz')
    with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as inp,gzip.open(dest,'wt',compresslevel=4) as out:
        for line in inp:
            r=json.loads(line);n=r['page'];folder=Path(b['bundle'])/'pages'/f'{n:05}'
            mapping=[]
            for p in r['groups']:
                for g in p:mapping.extend([(mapping[-1]+1) if mapping else 0]*len(g))
            new=dict(book=slug,page=n,reader_page=r['reader_page'],source=src,groups=r['groups'],editions=r['editions'].copy(),pairs={})
            for t,spec in r['pairs'].items():
                key=f'{slug}/{n}/{t}'
                source_ed=Edition.model_validate(r['editions'][src])
                head=heads.get((r['reader_page'],t))
                old=head['alignment'] if head else read(folder/f'{src}-{t}.json')
                assert digest(old)==spec['baseline']
                merged={**old,**{k:pane(old[k],mapping) for k in ('src','tgt')}}
                assert digest(merged)==spec['after']
                if key in changes:
                    e=changes[key]; assert e['before']==spec['after']
                    a=e['payload'];new['editions'][t]=e['edition']
                else:a=merged
                target=Edition.model_validate(new['editions'][t])
                docs={src:source_ed,t:target}
                for l,z,val in [(src,t,a),(t,src,reverse(a))]:
                    req=pair_request(docs,(l,z))
                    assert structurally_valid(AlignResponse.model_validate(val),req)
                    view=saved_reader_alignment(val,l,z)
                    assert structurally_valid(AlignResponse.model_validate(view),req)
                same_links=(a['align']==old['align'])
                same_text=(new['editions'][t]==r['editions'][t])
                # Even empty dictionary entries can disappear during a sparse repair.
                counts['verbatim_maps']+=int(same_links)
                counts['exact_target_text']+=int(same_text)
                counts['pairs']+=1
                new['pairs'][t]=dict(before_sha256=spec['baseline'],before_reverse_sha256=digest(reverse(old)),after_sha256=digest(a),
                    before_text_sha256=hashlib.sha256('\n\n'.join(' '.join(s['target'] for s in p['sentences']) for p in r['editions'][t]['paragraphs']).encode()).hexdigest(),
                    payload=a)
            counts['pages']+=1
            out.write(dump(new)+'\n')
    return dict(book=slug,source=src,edition_revision=b['edition_revision'],layout_sha256=b['layout_sha256'],file=dest.name,sha256=sha(dest),counts=counts)

if __name__=='__main__':
    PATCH.mkdir(exist_ok=True)
    langs=('en','fr','es','de','it')
    for l in langs:assert sha(INV/(l+'.json'))==sha(OUT/'parser-replay'/(l+'.json'))
    books=read(BASE/'release-selection.json')
    with ProcessPoolExecutor(4) as ex:
        results=list(ex.map(pack,books))
    total=sum((Counter(r['counts']) for r in results),Counter())
    assert (total['pages'],total['pairs'])==(4436,17744)
    manifest=dict(format=1,baseline_archive_sha256=read(BASE/'verification.json')['archive_sha256'],
        selection_sha256=sha(BASE/'release-selection.json'),published_heading_overlay_sha256=sha(Path('work/catalog-heading-corrections/replacements.json')),
        counts=total,source_inventory={l:sha(OUT/'parser-replay'/(l+'.json')) for l in langs},books=results)
    (PATCH/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(total,flush=True)
