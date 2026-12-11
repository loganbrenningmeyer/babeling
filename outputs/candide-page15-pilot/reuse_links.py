"""Rebuild sentence ownership from existing token maps, without scoring any words."""
from pathlib import Path
import json
from collections import defaultdict
from itertools import chain
from repair_catalog import structurally_valid, pair_request, TranslationResponsePayload, alignment_findings
from api.schemas.align import AlignResponse

out=Path(__file__).resolve().parent
page=Path('work/catalog-parser-backfill-v2/bundles/candide/pages/00015')
read=lambda f:json.loads(f.read_text())
report=read(out/'checks.json')
groups=report['groups']
remap={}
offset=0
for par in groups:
    for local_ids in par:
        new_id=len(set(remap.values()))
        for old in local_ids:
            remap[offset+old]=new_id
    offset+=sum(map(len,par))
editions={lang:TranslationResponsePayload.model_validate(read(out/(lang+'.json'))) for lang in ('fr','en','es','de','it')}
for lang in ('en','es','de','it'):
    name='fr-'+lang+'.json'
    original=read(page/name)
    fresh=read(out/name)
    panes={}
    for key in ('src','tgt'):
        old=original[key]
        by_par={p:list(dict.fromkeys(remap[i] for i in ids)) for p,ids in old['parToSentIds'].items()}
        by_sent=defaultdict(list)
        ids=[remap[i] for i in old['sentIds']]
        for token,sid in enumerate(ids):
            by_sent[str(sid)].append(token)
        panes[key]={**old,'sentIds':ids,'sentToWordIds':dict(by_sent),'parToSentIds':by_par,
                    'sentToParIds':{str(i):int(p) for p,seq in by_par.items() for i in seq}}
        assert panes[key]==fresh[key]
    kept={**original,**panes}
    dest=out/'reused-links'
    dest.mkdir(exist_ok=True)
    al=AlignResponse.model_validate(kept)
    assert structurally_valid(al,pair_request(editions,('fr',lang)))
    findings=alignment_findings(al,pair_request(editions,('fr',lang)))
    inverse={**kept,'src':kept['tgt'],'tgt':kept['src'],'align':{'srcToTgt':kept['align']['tgtToSrc'],'tgtToSrc':kept['align']['srcToTgt']}}
    assert structurally_valid(AlignResponse.model_validate(inverse),pair_request(editions,(lang,'fr')))
    for fn,data in [(name,kept),(lang+'-fr.json',inverse)]:
        (dest/fn).write_text(json.dumps(data,ensure_ascii=False))
    print(lang,'unchanged links, exact same sentence spans as rescored, sparse findings:',findings)
