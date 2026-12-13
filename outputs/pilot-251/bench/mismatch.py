import json,gzip,difflib
for f in ['student','pilot-06-251']:
 try:
    for line in gzip.open(f+'.jsonl.gz'):
        b,k,_,_,d=json.loads(line)
        old=json.load(gzip.open(b+'.gz'))['alignments'][k]
        for h in ('src','tgt'):
            a=old[h]['words'];c=d[h]['words']
            if a!=c:
                print(f,b,k,h,[(i,a[i:j],c[u:v]) for t,i,j,u,v in difflib.SequenceMatcher(None,a,c,autojunk=False).get_opcodes() if t!='equal'][:4])
 except EOFError:pass
