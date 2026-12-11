"""Collapse surplus target dots only at a certified source ellipsis crossing the same old slot edge."""
from collections import Counter,defaultdict
from copy import deepcopy
from itertools import accumulate
import gzip,json,re
from build import OUT,BASE,read,dump,digest,reverse,pane,checks,sparse
from repair_catalog import TranslationResponsePayload as Edition,pair_request,structurally_valid,source_request
from api.schemas.align import AlignResponse

runs=re.compile(r'[.…](?:\s*[.…])*')
def flat(s):return ''.join(s.split())
def dot_count(s):return s.count('.')+3*s.count('…')
def spanning(parts):
    edges=list(accumulate(len(s)+1 for s in parts))[:-1]
    for match in runs.finditer(' '.join(parts)):
        crossed={i for i,e in enumerate(edges) if match.start()<e<=match.end()-1}
        if crossed:yield match,crossed

def corrections(source,target):
    guards=[edges for m,edges in spanning(source) if dot_count(m[0])==3]
    old=' '.join(target);replacement=old; removed=set();changes=[]
    for m,edges in reversed(list(spanning(target))):
        hits=[g for g in guards if edges<=g or g<=edges]
        if dot_count(m[0])<=3 or len(hits)!=1:continue
        # Retain one original ellipsis using original characters. Preserve outside whitespace.
        token=flat(m[0]); offset=len(flat(old[:m.start()]))
        if '…' in token:
            keep={token.index('…')}
        else:
            keep={0,1,2}
        keep_text=''.join(c for i,c in enumerate(token) if i in keep)
        replacement=replacement[:m.start()]+keep_text+replacement[m.end():]
        removed.update(offset+i for i in range(len(token)) if i not in keep)
        changes.append([m[0],keep_text])
    return replacement,removed,changes

def strip_dots(a,changes):
    t=a['tgt']; words=[]; spaces=[]; sids=[];pids=[];mapping={}
    for sidstr,idx in sorted(t['sentToWordIds'].items(),key=lambda x:int(x[0])):
        sid=int(sidstr)
        if sid in changes:
            old,new,removed=changes[sid]
            assert flat(old)==flat(''.join(t['words'][i] for i in idx))
            pos=[i for i,c in enumerate(new) if not c.isspace()]
            cursor=offset=0
        for j in idx:
            word=t['words'][j];space=t['spaces'][j]
            if sid in changes:
                value=flat(word)
                sub=''.join(c for i,c in enumerate(value,offset) if i not in removed)
                assert all(c in '.…' for i,c in enumerate(value,offset) if i in removed)
                offset+=len(value)
                if not sub:continue
                k=cursor+len(sub)
                word=new[pos[cursor]:pos[k-1]+1]
                assert flat(word)==sub
                space=new[pos[k-1]+1:pos[k]] if k<len(pos) else t['spaces'][idx[-1]]
                cursor=k
            mapping[j]=len(words)
            words.append(word);spaces.append(space);sids.append(sid);pids.append(t['parIds'][j])
        if sid in changes:assert cursor==len(pos)
    bysent=defaultdict(list);bypar=defaultdict(list)
    for j,(s,p) in enumerate(zip(sids,pids)):
        bysent[str(s)].append(j);bypar[str(p)].append(j)
    target={**t,'words':words,'spaces':spaces,'parIds':pids,'sentIds':sids,'sentToWordIds':bysent,'parToWordIds':bypar}
    forward={i:[mapping[j] for j in js if j in mapping] for i,js in a['align']['srcToTgt'].items()}
    inverse={str(mapping[j]):rows for key,rows in a['align']['tgtToSrc'].items() if (j:=int(key)) in mapping}
    assert all(j in mapping for j,w in enumerate(t['words']) if any(c.isalnum() for c in w))
    return {**a,'tgt':target,'align':{'srcToTgt':forward,'tgtToSrc':inverse}}

def run():
    ruled=read(OUT/'reviewed-exceptions.json'); log=[]
    for b in read(BASE/'release-selection.json'):
        slug=b['id'];src=b['source']
        with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as f:
            for line in f:
                r=json.loads(line);n=r['page'];page=__import__('pathlib').Path(b['bundle'])/'pages'/f'{n:05}'
                if not any(re.search(r'(?:[.…]\s*){2,}',s['target']) for p in r['editions'][src]['paragraphs'] for s in p['sentences']):continue
                oldsrc=read(page/(src+'.json'))['paragraphs']
                for t in b['targets']:
                    key=f'{slug}/{n}/{t}'
                    edit=ruled.get(key)
                    ed=deepcopy(edit['edition'] if edit else r['editions'][t])
                    dest={};sid=-1;oldtarget=None
                    for p,part in enumerate(r['groups']):
                        for s,g in enumerate(part):
                            sid+=1
                            if len(g)<2:continue
                            old=ed['paragraphs'][p]['sentences'][s]['target']
                            if dot_count(old)<=3:continue
                            if oldtarget is None:oldtarget=read(page/(t+'.json'))['paragraphs']
                            src_parts=[oldsrc[p]['sentences'][i]['target'] for i in g]
                            tgt_parts=[oldtarget[p]['sentences'][i]['target'] for i in g]
                            if ' '.join(tgt_parts)!=old:continue
                            new,removed,events=corrections(src_parts,tgt_parts)
                            if events:
                                ed['paragraphs'][p]['sentences'][s]['target']=new
                                dest[sid]=(old,new,removed)
                                log.append(dict(book=slug,page=n,target=t,par=p,sent=s,events=events))
                    if not dest:continue
                    if edit:a=edit['payload']
                    else:
                        a=read(page/f'{src}-{t}.json')
                        if r['pairs'][t]['overlaid']:
                            e=next(e for e in read(__import__('pathlib').Path('work/catalog-heading-corrections/replacements.json')) if e['book']==slug and e['page']==r['reader_page'] and e['lang']==t)
                            a=e['alignment']
                        assert digest(a)==r['pairs'][t]['baseline']
                        mapping=[]
                        for seq in r['groups']:
                            for g in seq:mapping.extend([(mapping[-1]+1) if mapping else 0]*len(g))
                        a={**a,**{side:pane(a[side],mapping) for side in ('src','tgt')}}
                    fixed=strip_dots(a,dest)
                    editions={src:Edition.model_validate(r['editions'][src]),t:Edition.model_validate(ed)}
                    for l,z,val in [(src,t,fixed),(t,src,reverse(fixed))]:
                        assert structurally_valid(AlignResponse.model_validate(val),pair_request(editions,(l,z)))
                    ruled[key]={**(edit or {}),'before':r['pairs'][t]['after'],'edition':ed,'payload':fixed,'punctuation_slots':sorted(dest),
                                'flags':sorted(checks(source_request(editions[src]),editions[t],src,t))}
    with gzip.open(OUT/'final-overrides.json.gz','wt',compresslevel=4) as f:f.write(dump(ruled))
    (OUT/'punctuation-receipts.json').write_text(dump(log))
    print(len(ruled),'page-target exceptions;',len(log),'ellipsis slots',flush=True)
if __name__=='__main__':run()
