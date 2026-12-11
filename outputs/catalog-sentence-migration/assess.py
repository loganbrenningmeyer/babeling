"""Classify outstanding checks against their released sentence spans."""
import gzip,json,re,ast
from collections import Counter
from build import OUT,BASE,read,dump,pane,sparse

def flagged_sids(a):
    return { (side,a[side]['sentIds'][i]) for side,i in sparse(a) }
def run():
    with gzip.open(OUT/'final-overrides.json.gz','rt') as f:over=json.load(f)
    stats=Counter();warnings=[]
    for b in read(BASE/'release-selection.json'):
        slug,src=b['id'],b['source'];audit=read(OUT/(slug+'.audit.json'))
        stats['reviewed_initial_sparse']+=sum(i['kind']=='new_sparse' for i in audit['issues'])
        with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as f:
            for line in f:
                r=json.loads(line)
                for t in b['targets']:
                    k=f"{slug}/{r['page']}/{t}"
                    if k not in over:continue
                    val=over[k];mapping=[]
                    for p in r['groups']:
                        for g in p:mapping.extend([(mapping[-1]+1) if mapping else 0]*len(g))
                    old=read(__import__('pathlib').Path(b['bundle'])/'pages'/f"{r['page']:05}"/f'{src}-{t}.json')
                    if r['pairs'][t]['overlaid']:
                        e=next(e for e in read(__import__('pathlib').Path('work/catalog-heading-corrections/replacements.json')) if e['book']==slug and e['page']==r['reader_page'] and e['lang']==t)
                        old=e['alignment']
                    prior={(s,mapping[sid]) for s,sid in flagged_sids(old)}
                    a=val['payload']
                    for side,sid in sorted(flagged_sids(a)-prior):
                        words=' '.join(a[side]['words'][i] for i in a[side]['sentToWordIds'][str(sid)])
                        warnings.append(dict(case=k,kind='sparse',side=side,sid=sid,words=words))
                    for typ,p,msg in val.get('flags',[]):
                        if typ!='duplicate':warnings.append(dict(case=k,kind=typ,detail=msg))
                        else:
                            x,y=ast.literal_eval(msg)
                            info=[r['editions'][src]['paragraphs'][p]['sentences'][s]['target'] for p,s in [x,y]]
                            if not any(i['kind']=='duplicate' and i['page']==r['page'] and i['target']==t and i['message']==msg for i in audit['issues']):
                                warnings.append(dict(case=k,kind='duplicate',source=info))
    (OUT/'post-review.json').write_text(dump(dict(stats=stats,warnings=warnings)))
    for w in warnings:print(w)
if __name__=='__main__':run()
