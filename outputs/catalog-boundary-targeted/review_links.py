from extract import *
from difflib import SequenceMatcher
def edges(a):return {(int(i),j) for i,js in a['align']['srcToTgt'].items() for j in js}
def main():
    old={(r['book'],r['page']):r for l in gzip.open(D/'baseline.jsonl.gz','rt') if (r:=json.loads(l))}
    booklinks=[]
    for l in gzip.open(D/'targeted.jsonl.gz','rt'):
        r=json.loads(l);slug,n=r['book'],r['page'];base=old[slug,n]
        for t,pair in r['pairs'].items():
            a=pair['payload'];b=base['pairs'][t]
            mapping={i+k:j+k for i,j,c in SequenceMatcher(None,b['tgt']['words'],a['tgt']['words'],autojunk=False).get_matching_blocks() for k in range(c)}
            new=edges(a)-{(i,mapping[j]) for i,j in edges(b) if j in mapping}
            if new:
                seq=[]
                for i,j in sorted(new):
                    key=len(booklinks);u=a['src']['words'][i];v=a['tgt']['words'][j]
                    booklinks.append([slug,n,t,i,j,u,v]);seq.append(f'{key}:{u}/{v}')
                print(t,', '.join(seq))
    (D/'review-links.json').write_text(dump(booklinks))
if __name__=='__main__':main()
