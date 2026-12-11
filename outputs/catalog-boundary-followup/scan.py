"""Count distinct source events against the effective candidate's stored sentence IDs."""
import gzip,json,re
from pathlib import Path
from collections import Counter
out=Path(__file__).resolve().parent
stage=out.parent/'catalog-sentence-migration/candidate'
read=lambda p:json.loads(p.read_bytes())
patterns={
 'fr_title':('fr',r'(?<!\w)(?:Mr|Mrs|Mlle|Mme|M|Dr)\.[ \t\u00a0\u202f]+(?=[A-ZÀ-ÖØ-Þ])'),
 'it_title':('it',r'(?<!\w)(?i:dott|dr|sig|prof)\.[ \t\u00a0\u202f]+(?=[A-ZÀ-ÖØ-Þ])'),
 'fr_attribution':('fr',r'''[?!…][ \t\u00a0\u202f]*»[ \t\u00a0\u202f]*,?[ \t\u00a0\u202f]*(?=(?:dit|demanda|répondit|reprit|ajouta|fit|cria|s[’']écria|murmura|poursuivit|répliqua|observa|continua|soupira)(?:-(?:t-)?(?:il|elle|on|je)|\b))'''),
 'fr_turn':('fr',r'[.?!…][ \t\u00a0\u202f]*»[ \t\u00a0\u202f]*«'),
 'it_turn':('it',r'[.?!…][ \t\u00a0\u202f]*»[ \t\u00a0\u202f]*«'),
 'es_turn':('es',r'\?([ \t\u00a0\u202f]*)¡'),
}
def flat(v):return ''.join(v.split())
def run():
 events=[];denom=Counter()
 for b in read(Path('work/catalog-parser-backfill-v2/production-staging/release-selection.json')):
  lang=b['source']
  if lang not in {'it','fr','es'}:continue
  base=Path(b['bundle']); pats=[(k,re.compile(rx)) for k,(l,rx) in patterns.items() if l==lang]
  with gzip.open(stage/(b['id']+'.jsonl.gz'),'rt') as f:
   overlay={r['page']:r['editions'][lang] for line in f if (r:=json.loads(line))}
  for physical in read(base/'layout.json')['pages']:
   raw='\n\n'.join(x['text'] for x in physical['blocks'] if x['type']=='text' and x['text'].strip())
   full=flat(raw);positions=[i for i,c in enumerate(raw) if not c.isspace()];off=0
   for n in physical['catalog_pages']:
    ed=overlay.get(n) or read(base/'pages'/f'{n:05}'/(lang+'.json'))
    denom[lang]+=1
    for p in ed['paragraphs']:
     ss=[v['target'] for v in p['sentences']];string=''.join(map(flat,ss));off=full.index(string,off);end=off+len(string)
     txt=raw[positions[off]:positions[end-1]+1];off=end
     cuts=[];v=0
     for s in ss[:-1]:v+=len(flat(s));cuts.append(v)
     if lang=='es':
      for seq in re.finditer(r'\?[ \t\u00a0\u202f]*¡[^!?¿¡\n]+!(?P<space>[ \t\u00a0\u202f]+)(?=[A-ZÁÉÍÓÚÜÑ])',txt):
       hi=len(flat(txt[:seq.end()]))
       events.append(dict(kind='es_after',book=b['id'],page=n,par=p['par_id'],at=hi,hi=hi,cuts=[hi] if hi in cuts else [],wanted=[hi],flag=hi not in cuts,context=txt[max(0,seq.start()-35):seq.end()+80],match=seq[0]))
     for kind,regex in pats:
      for m in regex.finditer(txt):
       lo=len(flat(txt[:m.start()]));hi=lo+len(flat(m[0]))
       if kind.endswith('title'): wanted=[];suspect=[hi] if hi in cuts else []
       elif kind.endswith('attribution'):wanted=[];suspect=[v for v in cuts if lo<v<=hi]
       else:wanted=[hi-1];suspect=[v for v in cuts if lo<v<=hi and v!=hi-1]+([hi-1] if hi-1 not in cuts else [])
       events.append(dict(kind=kind,book=b['id'],page=n,par=p['par_id'],at=lo,hi=hi,cuts=[c for c in cuts if lo<c<=hi],wanted=wanted,flag=bool(suspect),context=txt[max(0,m.start()-64):m.end()+90],match=m[0]))
 (out/'events.json').write_text(json.dumps(events,ensure_ascii=False))
 print(denom)
 for k in patterns:
  a=[v for v in events if v['kind']==k];d=[v for v in a if v['flag']]
  print(k,len(a),len(d),len({(v['book'],v['page']) for v in d}),Counter(v['match'].strip() for v in d).most_common(10))
if __name__=='__main__':run()
