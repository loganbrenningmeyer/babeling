"""Find existing repeated target ellipses exposed inside newly joined reading units."""
import gzip
import json
import re
from build import BASE,OUT,read,dump
dots=re.compile(r'(?:…|\.{3})\s*(?:…|\.{3})')
out=[]
for b in read(BASE/'release-selection.json'):
    with gzip.open(OUT/(b['id']+'.jsonl.gz'),'rt') as f:
        for line in f:
            r=json.loads(line)
            for p,groups in enumerate(r['groups']):
                for s,g in enumerate(groups):
                    if len(g)==1:continue
                    src=r['editions'][b['source']]['paragraphs'][p]['sentences'][s]['target']
                    if dots.search(src):continue
                    for t in b['targets']:
                        target=r['editions'][t]['paragraphs'][p]['sentences'][s]['target']
                        if dots.search(target):
                            out.append(dict(book=b['id'],page=r['page'],lang=t,par=p,sent=s,source=src,target=target))
(OUT/'ellipsis-candidates.json').write_text(dump(out))
