from extract import *
def inspect(r,e):
    output={};src=r['source']
    for t,a in r['pairs'].items():
        p,q=a['src'],a['tgt']; i=pos(p,e,(e['wanted'] or e['cuts'])[0]);sid=p['sentIds'][i]
        if not e['wanted']:
            j=q['sentToWordIds'][str(sid)][0]
            output[t]=span(q,range(max(0,j-8),j))+' | '+span(q,range(j,min(j+8,len(q['words']))))
            continue
        sids={sid}
        if e['cuts']:sids.add(p['sentIds'][pos(p,e,e['cuts'][0])])
        ss=[i for s in sorted(sids) for i in p['sentToWordIds'][str(s)]]
        tt=[i for s in sorted(sids) for i in q['sentToWordIds'][str(s)]]
        links=[(x,y) for x in ss for y in a['align']['srcToTgt'].get(str(x),[])]
        mark='?' if e['kind']=='es_turn' else '!'
        cand=[]
        for j in tt[1:]:
            last=q['words'][j-1]
            context=span(q,range(max(tt[0],j-4),j))
            cross=sum((x<i)!=(y<j) for x,y in links)
            anchors={x<i for x,y in links if (x<i)==(y<j) and any(c.isalpha() for c in p['words'][x]) and any(c.isalpha() for c in q['words'][y])}
            score=(len(anchors)<2,cross+(0 if last.endswith(mark) else 0.35 if last.endswith(tuple('.!?…')) else 0.5 if mark in context[-4:] else 1.8),abs((j-tt[0])/len(tt)-(i-ss[0])/len(ss)))
            cand.append((score,j,cross))
        if not cand:output[t]=None;continue
        _,j,cross=min(cand)
        output[t]=dict(j=j,cross=cross,anchored=not min(cand)[0][0],left=span(q,range(tt[0],j)),right=span(q,range(j,tt[-1]+1)))
    return output
if __name__=='__main__':
    ev=read(D/'events.json');reviews={}
    for line in gzip.open(D/'baseline.jsonl.gz','rt'):
        r=json.loads(line)
        for k in r['ks']:
            v=inspect(r,ev[k]);reviews[k]=v
            print(k,ev[k]['kind'],ev[k]['context'][-125:])
            for t,s in sorted(v.items()):
                print(' ',t,(s['left'][-40:]+' | '+s['right'][:38]+'  ['+str(s['cross'])+']') if isinstance(s,dict) else s)
    (D/'proposals.json').write_text(dump(reviews))
