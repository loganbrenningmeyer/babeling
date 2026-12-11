import ast
from collections import Counter,defaultdict
import gzip,json
from pathlib import Path
from build import OUT,BASE,read,dump

def adjudicate():
    details=[]
    for book in read(BASE/'release-selection.json'):
        slug,src=book['id'],book['source']
        issues=read(OUT/(slug+'.audit.json'))['issues']
        bypage=defaultdict(list)
        for issue in issues:bypage[issue['page']].append(issue)
        with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as inp:
            for raw in inp:
                r=json.loads(raw)
                for issue in bypage[r['page']]:
                    t=issue['target']
                    d=dict(book=slug,source=src,page=r['page'],target=t,kind=issue['kind'])
                    def slot(l,p,s):
                        return r['editions'][l]['paragraphs'][p]['sentences'][s]['target']
                    if issue['kind']=='duplicate':
                        x,y=ast.literal_eval(issue['message'])
                        previous=set()
                        for m in issue['before']:
                            a,b=ast.literal_eval(m)
                            previous.add((a,b))
                        if ((x[0],r['groups'][x[0]][x[1]][-1]),(y[0],r['groups'][y[0]][y[1]][0])) in previous:
                            continue
                        d.update(location=[x,y],left=slot(src,*x),right=slot(src,*y),tl=slot(t,*x),tr=slot(t,*y))
                    elif issue['kind']=='quote':
                        import re
                        x,y=[tuple(int(v)-1 for v in re.findall(r'\d+',k)) for k in ast.literal_eval(issue['message'])]
                        a=r['groups'][x[0]][x[1]][-1];b=r['groups'][y[0]][y[1]][0]
                        old=(f'p{x[0]+1}s{a+1}',f'p{y[0]+1}s{b+1}')
                        if str(old) in issue['before']:continue
                        d.update(left=slot(src,*x),right=slot(src,*y),tl=slot(t,*x),tr=slot(t,*y))
                    elif issue['kind']=='coverage':
                        if issue['message'] in issue['before']:continue
                        d.update(detail=issue['message'],left=slot(src,issue['par'],0),tl=slot(t,issue['par'],0))
                    else:
                        a=read(Path(book['bundle'])/'pages'/f"{r['page']:05}"/f'{src}-{t}.json')
                        d['words']={side:' '.join(a[side]['words'][i] for key,i in issue['tokens'] if side==key) for side in ['src','tgt']}
                        d['tokens']=issue['tokens']
                    details.append(d)
    (OUT/'triage.json').write_text(dump(details))
if __name__=='__main__': adjudicate()
