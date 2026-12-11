"""Build a read-only, source-pinned, whole-slot migration from the release inventory."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import gzip
import hashlib
import json
import re

from api.schemas.align import AlignResponse
from api.services.translation_pipeline import alignment_issue
from catalog_quotation_scope import quote_candidates
from catalog_translation_validation import coverage_errors, duplicate_pairs
from repair_catalog import TranslationResponsePayload as Edition, pair_request, source_request, structurally_valid

OUT = Path(__file__).resolve().parent
BASE = Path('work/catalog-parser-backfill-v2/production-staging')
INV = OUT.parent/'catalog-boundary-migration'
def read(path):
    return json.loads(path.read_bytes())
def dump(x):
    return json.dumps(x, ensure_ascii=False, separators=(',',':'))
def digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, separators=(',',':'), sort_keys=True).encode()).hexdigest()

def groups_for(edition, changes):
    removed = {c['par']:set(c['removed']) for c in changes}
    assert not any(c['added'] for c in changes)
    groups, mapping = [], []
    for p in edition['paragraphs']:
        groups.append([])
        offset = 0
        cuts = set(removed.get(p['par_id'], ()))
        consumed = set()
        for i, s in enumerate(p['sentences']):
            assert s['sent_id']==i
            if i and offset in cuts:
                consumed.add(offset)
            else:
                groups[-1].append([])
            groups[-1][-1].append(i)
            offset += len(''.join(s['target'].split()))
        assert consumed==cuts
    for para in groups:
        for group in para:
            new = mapping[-1]+1 if mapping else 0
            mapping.extend([new]*len(group))
    return groups,mapping

def merge(edition, groups):
    paras=[]
    for p,part in zip(edition['paragraphs'],groups,strict=True):
        old=p['sentences']
        assert [i for g in part for i in g]==list(range(len(old)))
        new=[dict(sent_id=sid,target=' '.join(old[i]['target'] for i in group)) for sid,group in enumerate(part)]
        assert ' '.join(s['target'] for s in old)==' '.join(s['target'] for s in new)
        paras.append(dict(par_id=p['par_id'],sentences=new))
    return Edition.model_validate(dict(paragraphs=paras))

def pane(old,mapping):
    ids=[mapping[i] for i in old['sentIds']]
    words=defaultdict(list)
    for i,sid in enumerate(ids):
        words[str(sid)].append(i)
    by_par={p:list(dict.fromkeys(mapping[i] for i in sids)) for p,sids in old['parToSentIds'].items()}
    return {**old,'sentIds':ids,'sentToWordIds':dict(words),'parToSentIds':by_par,
            'sentToParIds':{str(i):int(p) for p,ids in by_par.items() for i in ids}}

def reverse(a):
    return {**a,'src':a['tgt'],'tgt':a['src'],'align':{'srcToTgt':a['align']['tgtToSrc'],'tgtToSrc':a['align']['srcToTgt']}}

def checks(req, target, src, tgt):
    findings=coverage_errors(req,target,src,tgt)
    return {('coverage',p,line) for p,msg in findings.items() for line in msg.splitlines()} | {
        ('quote',p,str(pair)) for p,pairs in quote_candidates(req,target,src,tgt).items() for pair in pairs} | {
        ('duplicate',pair[0][0],str(pair)) for pair in duplicate_pairs(req,target)}

def sparse(p):
    found=set()
    for side,links in [('src','srcToTgt'),('tgt','tgtToSrc')]:
        domain=p[side]
        for sid,indices in domain['sentToWordIds'].items():
            meaningful=[i for i in indices if any(c.isalnum() for c in domain['words'][i])]
            run=[]
            for i in meaningful+[None]:
                if i is not None and not p['align'][links].get(str(i)):
                    run.append(i)
                else:
                    if len(run)>=8 or len(run)>=4 and len(run)==len(meaningful):
                        found.update((side,i) for i in run)
                    run=[]
    return found

def build(job):
    book,inventory,overlays=job
    slug,src=book['id'],book['source']
    base=Path(book['bundle'])
    assert hashlib.sha256((base/'layout.json').read_bytes()).hexdigest()==book['layout_sha256']
    layout=read(base/'layout.json')
    page_ids=[n for p in layout['pages'] for n in (p['catalog_pages'] or [None])]
    page_numbers={n:i for i,n in enumerate(page_ids,1) if n is not None}
    counts=Counter()
    issues=[]
    target_counts=Counter()
    shard=OUT/(slug+'.jsonl.gz')
    tmp=shard.with_suffix('.partial')
    with gzip.open(tmp,'wt',encoding='utf8',compresslevel=3) as f:
        for item in inventory:
            n=item['page']; page=base/'pages'/f'{n:05}'
            old={l:read(page/(l+'.json')) for l in [src,*book['targets']]}
            applied={}
            for t in book['targets']:
                e=overlays.get((page_numbers[n],t))
                if e:
                    s=old[t]['paragraphs'][e['par']]['sentences'][e['sent']]
                    assert s['target']==e['old']
                    s['target']=e['new']
                    applied[t]=e
            groups,mapping=groups_for(old[src],item['changes'])
            counts['pages']+=1
            counts['joins']+=len(mapping)-len(set(mapping))
            ed={l:merge(v,groups) for l,v in old.items()}
            req=source_request(ed[src])
            original={l:Edition.model_validate(v) for l,v in old.items()}
            oldreq=source_request(original[src])
            record=dict(book=slug,page=n,reader_page=page_numbers[n],source=src,groups=groups,
                        editions={l:e.model_dump() for l,e in ed.items()},pairs={})
            for t in book['targets']:
                a=applied[t]['alignment'] if t in applied else read(page/f'{src}-{t}.json')
                assert alignment_issue(req,ed[t]) is None
                new={**a,**{s:pane(a[s],mapping) for s in ('src','tgt')}}
                for left,right,value in [(src,t,new),(t,src,reverse(new))]:
                    assert structurally_valid(AlignResponse.model_validate(value),pair_request(ed,(left,right)))
                assert new['align']==a['align']
                flags=checks(req,ed[t],src,t)
                if flags:
                    before=checks(oldreq,original[t],src,t)
                    for typ,p,msg in sorted(flags):
                        issues.append(dict(page=n,target=t,kind=typ,par=p,message=msg,
                            before=[m for k,op,m in sorted(before) if k==typ and op==p]))
                extra=sparse(new)-sparse(a)
                if extra:
                    issues.append(dict(page=n,target=t,kind='new_sparse',tokens=sorted(extra)))
                record['pairs'][t]=dict(baseline=digest(a),after=digest(new),overlaid=t in applied)
                target_counts[t]+=1
                counts['links']+=sum(map(len,a['align']['srcToTgt'].values()))
                counts['heading_overlays']+=int(t in applied)
            f.write(dump(record)+'\n')
    tmp.replace(shard)
    res=dict(book=slug,source=src,counts=counts,targets=target_counts,issues=issues,shard_sha256=hashlib.sha256(shard.read_bytes()).hexdigest())
    (OUT/(slug+'.audit.json')).write_text(dump(res))
    return slug,counts['pages'],len(issues)

if __name__=='__main__':
    rows=read(BASE/'release-selection.json')
    bybook=defaultdict(list)
    for lang in ['fr','de','en','it','es']:
        for item in read(INV/(lang+'.json'))['changed_pages']:
            bybook[item['book']].append(item)
    headings=defaultdict(dict)
    for e in read(Path('work/catalog-heading-corrections/replacements.json')):
        key=e['page'],e['lang']
        assert key not in headings[e['book']]
        headings[e['book']][key]=e
    with ProcessPoolExecutor(5) as workers:
        for row in workers.map(build,[(r,bybook[r['id']],headings[r['id']]) for r in sorted(rows,key=lambda r:-len(bybook[r['id']]))]):
            print(*row,flush=True)
