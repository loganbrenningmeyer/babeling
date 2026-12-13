import csv,base64
from pathlib import Path
import matplotlib.pyplot as plt
def data(file):
 return {(r['lang'],r['source']):{k:int(v) for k,v in r.items() if k not in ('source','lang')} for r in csv.DictReader(open(file+'.csv'))}
first=data('first')
d=data('second')
names=dict(fr='French',es='Spanish',it='Italian',en='English',de='German')
B,C,S,H='Rebuild','Cleaned','Specialists','WithHeadwords'
def pct(r,a='correct',b='n'):return r[a]*100/r[b]
fig,ax=plt.subplots(figsize=(12,6.6))
fig.subplots_adjust(0,0,1,1)
ax.set(xlim=(0,12),ylim=(0,6.6));ax.axis('off')
ink='#172f48';green='#007569';red='#b14428';gray='#51677a'
def t(x,y,s,size=11,color=ink,w='normal',ha='left'):
 ax.text(x,y,s,fontsize=size,va='center',ha=ha,color=color,weight=w)
t(.36,6.15,'Can the dictionary find the correct base word?',20,ink,'bold')
t(.36,5.75,'Second test set  •  Share of inflected tokens with the reference answer anywhere in the list. Higher is better.',11,gray)
for x,label in zip([.36,2.4,3.62,4.9,6.1,8.13,10.1,11.55],['Language','Tokens','Cleaned','Specialists','Hybrid','Change vs. cleaned','Gained','Lost']):
 t(x,5.18,label,10,gray,'bold','left' if x==.36 else 'right')
for i,(l,name) in enumerate(names.items()):
 y=4.67-i*.63
 if not i%2:ax.axhspan(y-.3,y+.3,xmin=.021,xmax=.975,color='#f1f5f7')
 r=d[l,H];diff=pct(r)-pct(d[l,C]);color=green if diff>0 else red
 t(.36,y,name,12,ink,'bold')
 for x,s in [(2.4,f"{r['n']:,}"),(3.62,f'{pct(d[l,C]):.2f}%'),(4.9,f'{pct(d[l,S]):.2f}%'),(6.1,f'{pct(r):.2f}%'),(10.1,f"+{r['gain']:,}"),(11.55,f"−{r['loss']:,}")]:
  t(x,y,s,11,ink,'bold' if x==6.1 else 'normal','right')
 ax.plot([6.56]*2,[y-.18,y+.18],color=gray,lw=.8)
 ax.barh(y,diff*.28,left=6.56,height=.15,color=color)
 t(8.62,y,f'{diff:+.2f} pp',10,color,'bold','right')
t(.36,1.50,'Book sample  •  Occurrences with more than 10 suggested base words  /  619,650 tokens  •  Lower is better',11,ink,'bold')
for i,(model,label) in enumerate([(B,'Raw rebuild'),(C,'Cleaned'),(H,'Hybrid')]):
 n=sum(d[l,model]['wide'] for l in names)
 x=.36+i*3.97;t(x,1.06,label,10,gray);ax.barh(1.06,n/25500,left=x+1.02,height=.14,color=gray if i==0 else green);t(x+2.67,1.06,f'{n:,}',11,ink,'bold')
t(.36,.59,'Cleaned and raw recall matched on this test. Gains and losses count changed outcomes versus the raw rebuild.',10,gray)
t(.36,.30,'pp = percentage points. A shorter list can still contain errors. Neither measure tests which meaning fits a sentence.',10,gray)
fig.savefig('evaluation.png',dpi=190)
html="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Babeling | Morphology trials</title><style>body{font:17px/1.55 system-ui;color:#172f48;max-width:1060px;margin:5% auto;padding:0 3%}h1,h2{line-height:1.2}h2{margin-top:2em}p{max-width:85ch}a,b{color:#007569}table{font-size:14px;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{text-align:right;padding:.45em}td:first-child,th:first-child{text-align:left}tr:nth-child(even){background:#eff5f7}div{overflow:auto}img{width:100%}</style>
<b>BABELING  /  DICTIONARY RESEARCH</b><h1>Which sources can we trust for base words?</h1>
<p>Use specialist evidence alongside explicit inflection records. Italian and German gain recall on both tests. French, Spanish and English lose some answers on both. The German result depends strongly on the text. No test here establishes that every proposed link is valid.</p>"""
html+='<img alt="Validation recall and catalog ambiguity" src="data:image/png;base64,'+base64.b64encode(Path('evaluation.png').read_bytes()).decode()+'">'
html+="""<h2>What each source adds</h2><p>Test A guided rule development. Test B uses different texts. Each recall column counts how often the annotated base word was present. “Linked” also requires a matching dictionary headword. “Alone” requires the correct answer to be the only candidate. Other answers can be legitimate, so this is a measure of ambiguity. “Books” counts any headword match, even a wrong one.</p>"""
sets=['GSD / Sequoia','AnCora / GSD','ISDT / VIT','EWT / GUM','GSD / HDT']
notes=['Check exact capitalization first. Abbreviations such as M. for monsieur require separate rules.','Keep haber alongside hay. Review shortened words such as muy (annotated mucho) before changing the dictionary.','Combining sources recovers forms missed by either alone. Review shortened forms such as ben for bene.','The hybrid adds contraction rules. Split forms such as wo in won’t still need context. WordNet can suggest pas for pass.','Review compounds and ordinal conventions. For ersten, HDT expects erst while the hybrid returns erste and erster. The larger second sample is from a different domain.']
for (l,name),setspec,note in zip(names.items(),sets,notes):
 r=d[l,H]
 html+=f"""<h3>{name} · {setspec}</h3><p>{note}</p><div><table><tr><th>Source</th><th>A / {first[l,H]['n']:,}</th><th>B / {r['n']:,}</th><th>B linked</th><th>B alone</th><th>Books / {r['catalog']:,}</th></tr>"""
 for k in [B,C,'Explicit','UniMorph','Morphalou','Morph-it!','Apertium','WordNet','DWDSmor',S,'Layered',H]:
  if (l,k) not in d:continue
  x=d[l,k]
  label={H:'Hybrid',B:'Raw rebuild','Layered':'Fallback only'}.get(k,k)
  html+='<tr><td>'+label+'</td>'+''.join(f'<td>{a:.2f}%</td>' for a in [pct(first[l,k]),pct(x),pct(x,'linked'),pct(x,'sole'),pct(x,'match','catalog')])+'</tr>'
 html+='</table></div>'
html+="""<h2>Known links and new failure cases</h2><div><table><tr><th>Candidate list</th><th>Valid links kept / 80 ↑</th><th>Known errors kept / 11 ↓</th></tr>"""
for k in [B,C,S,H]:
 html+=f"<tr><td>{'Hybrid' if k==H else k}</td><td>{80-sum(d[l,k]['missed_controls'] for l in names)}</td><td>{sum(d[l,k]['bad_links'] for l in names)}</td></tr>"
html+="""</table></div><p>These targeted checks were known during development. The cleaned replay still includes Spanish casas → cebra. The hybrid excludes it and French je → travailler. It preserves both être and suivre for suis. It also keeps competing entries for went, including wend. Never automatically select the first answer.</p>
<p>In a separate exact-case check, Morphalou’s uppercase ET → T and EN → N disappeared for lowercase et and en. The same check preserved ai → avoir, n’ → ne and both readings of suis. The main benchmark still uses lowercase throughout. Store original spelling, grammatical category, source version, flags and license with each link. Use normalized spellings as search aliases. Review a fresh sample of individual links per language, including rare and literary forms, before promotion.</p>
<h2>How to interpret the trial</h2>
<p>Raw means the local Wiktionary rebuild, not production. Cleaned replays the audit’s filters. Explicit uses direct headwords and dedicated form records with an existing target entry. Specialists combines all language-specific sources shown except UniMorph, a separate comparison. Fallback uses Explicit only when specialists find no linked result. Hybrid always combines both and adds English rules for ’m, ’re, ’ve, ’ll, ’d and ’s. No LLM or sentence-level selection.</p>
<p>Each <a href="https://universaldependencies.org/format.html">Universal Dependencies</a> test uses letter-containing individual syntactic words tagged noun, verb, auxiliary, adjective or adverb whose reference base differs from their spelling after lowercasing, Unicode normalization, apostrophe normalization and œ → oe. Repeated words count repeatedly. This excludes many function words and tests already split contractions. Book coverage uses the aligned tokens on ten sampled pages per book, English paired with French and other languages paired with English. The threshold of ten flags unusually long lists. Neither list length nor benchmark recall estimates false-link rates.</p>
<p>Sources include <a href="https://repository.ortolang.fr/api/content/morphalou/v3.1/">Morphalou 3.1</a>, <a href="https://github.com/apertium">Apertium</a> static dictionary expansions for Spanish, Italian, German and English, <a href="https://docs.sslmit.unibo.it/doku.php?id=resources%3Amorph-it">Morph-it! 0.4.8</a>, <a href="https://www.nltk.org/howto/wordnet.html">WordNet via NLTK</a>, <a href="https://github.com/zentrum-lexikographie/dwdsmor">DWDSmor Open</a> and <a href="https://github.com/unimorph">UniMorph</a> tables. Results apply to these extraction methods. Sources may share upstream evidence. Redistribution rights have not been cleared.</p>"""
Path('report.html').write_text(html)
