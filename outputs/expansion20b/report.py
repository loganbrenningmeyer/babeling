from span import *
from html import escape as esc
from zipfile import ZipFile
from bs4 import BeautifulSoup
import matplotlib.pyplot as plt
import csv
notes="""Keep all three calls to Cuthbert. Balance the repeated Spanish exclamation marks and remove the stranded openers.
The question and reply both use bring. Spanish trajo correctly occurs twice.
The death image is present. Preserve the English forms thou, thee and you explicitly to avoid changing the contrast to German plural.
Restore the summer sentence to French. The saved French draft still contains an English question.
The Spanish cousin in Boston is a plausible reading. The reviewer offers an alternative but establishes no contradiction.
Redistribute the dialogue from p2s2 onward. The attribution absorbs the next speech.
Verstehst / du? maps naturally to one Italian word. Join the split or use a natural two-word construction.
Move Pepe Poquita Cosa back to p3s2 and restore the end of the paragraph.
Trim the demolition sentence to its own clause and check its successor.
Preserve the rarity of the visits as well as their purpose.
Restore Doña Perfecta to p3s4 and rebalance the surrounding paragraph.
Join the detached inverted exclamation mark to Ay before translating. Update all editions together.
=
=
=
Keep the date abbreviation ant. de J. C. together. The current keys split the date, leaving an empty or punctuation-only continuation. Preserve the glossary.
=
=
=
=
=
=
=
The apostrophe in ’Tis was treated as a closing quote. Keep Tobin’s speech open.
Restore McCaskey’s speech through ’Tis. Restrict the edit to punctuation.
Use a singular Italian verb matching il denaro in the rhetorical reply.
Restore the speaker attribution and place the rest of the question in p5s3.
Separate the hunters and tiger from the call to hurry.
Restore the question about the redcoats’ island. The reply has moved one key early.
Separate the following speech from the threat about the animal.
Move Sandokan’s attribution out of the warning.
Keep the Sepoy sentence separate from the following exclamation.
Keep the storyteller’s German quotation open across the following narrative.
Repartition the Laurence dialogue through the empty p4s2.
Move the reply Eh bien, et alors back into p8s1.
Restore the dress and hat instructions. Move subsequent dialogue back through p6s3.
Restore the direct Spanish question and both question marks.
Separate the formality and diamond sale from the preceding statement.
Review the captain’s command and restore the missing final slot. A quote edit alone is insufficient.
Reconstruct the shifted passage through p14s2 and verify paragraph 11 in full.
Move the earlier conversation about the office to its own sentence.
Separate Eh from the reassurance and the attribution.
Separate the question about marriage from the preceding declaration.
Restore Benedetto under its own key and separate the whispered attribution.
Rebuild the passage against the French. Three blanks and large displacement make a single-slot fix unsafe.
Remove the spill into p4s2 and keep the existing matching lines.
The stored German says mein Versprechen. The reviewer cites Ihr Versprechen, which is absent from this sentence.
Move the farewell to its own slot.
Villefort continues speaking. Remove the premature German closing quote.
Both the departure and its echo are present in the French.
Repartition the thought, attribution and hélas across p12. The stored draft still has shifted lines.
Restore the question at p13s1 and move the answer back.
Restore the sermon passage through p10s1 without duplicating the clause.
Restore the exclamation and separate the following speaker.
Keep VV. RR. together as one honorific. Check the clauses shifted after it.
=
=
Attach the isolated Spanish opener to the next exclamation before translation.
=
Separate the speaker and reaction from Freilich and recover the subsequent slots.
Keep Oh separate from the address and use consistent dialogue punctuation.
Rejoin the split question ending Votre Éminence. The title has moved into the preceding German slot.
Remove spill from p6s2 and put the questions back in their matching slots.
Separate the servant’s absence from the note.
Preserve the innkeeper’s approach once in the correct slot.
Restore the account of Athos’s imprisonment and move the instructions back.
Restore the question and shift the replies back through p19s2.
The French repeats éclairer in the request and the reply. The English echo is appropriate.
Separate Oh from the following question about the shopkeeper.
Restore the short rhetorical question and separate the speech tag.
Rebuild the displaced passage. Check the final three blank paragraphs.
Move the unicorn hypothesis back to p2s1 and verify the remaining sequence.
Repartition the pressure discussion including the question to Ned. Three final slots are blank.
The repeated French calls for help correspond to the repeated Hilfe.
Use singular formal Spanish for the addressee, consistent with monsieur.
Move Are they fighting to the following question.""".splitlines()
assert len(notes)==len(files)==76
for i,n in enumerate(notes):
 if n=='=':notes[i]=notes[i-1]
sets={'Keep':{1,4,46,49,67,73},'Boundary':{6,*range(11,23),*range(54,59),61},'Punctuation':{0,23,24,32,36,48},'Wording':{2,9,25,74}}
def label(i):return next((k for k,v in sets.items() if i in v),'Displacement')
counts=read(Path('counts.json')); local=read(Path('local.json'))
html=['''<!doctype html><meta charset="utf-8"><title>Run 2 review</title><style>body{max-width:1100px;margin:40px auto;color:#18354b;font:16px/1.5 system-ui}td,th{padding:7px;border-bottom:1px solid #ccd7df;text-align:left;vertical-align:top;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse}details table{table-layout:fixed}summary{padding:10px;cursor:pointer}details{border-top:1px solid #ccd7df}tr.focus{background:#fff1cc}small{color:#526578}h2{margin-top:42px}h3{color:#145f60}nav a{margin-right:20px}</style><h1>Run 2 · Validation review</h1><nav><a href="#held">Translation decisions</a><a href="#drops">Anne chapter openings</a><a href="#spans">Sparse links</a></nav><p>December 13, 2026 · Local audit before edits. 7,516 pages, 29,988 accepted translations and 74,867 saved pair alignments checked. Every absent pair involves at least one held translation. Structural validity does not guarantee translation accuracy.</p><table><tr><th>Book</th><th>Pages</th><th>Held pages</th><th>Held translations</th><th>Missing pairs</th><th>Span checks</th></tr>''']
for b,c in counts.items():html.append('<tr><td>'+b+'</td>'+''.join(f'<td>{v}</td>' for v in [c[k] for k in ['pages','held_pages','holds','missing_pairs','spans']])+'</tr>')
html.append('</table><h2 id="held">Held translations</h2><p>Proposed decisions only. Expand each row to compare the stored draft with the source. Yellow highlights show cited keys or blanks. Reviewer messages can describe a different repair attempt.</p>')
with open('decisions.csv','w') as out:
 w=csv.writer(out);w.writerow(['Book','Page','Source','Target','Recommendation','Reason','Hold file'])
 for i,f in enumerate(files):
  b,n,s,l,pg,x=case(f);a=lines(read(pg/(s+'.json')));t=lines(x['draft'])
  w.writerow([b,n,s,l,label(i),notes[i],str(f.relative_to(root))])
  html.append(f'<details><summary>{label(i)} · {b} · {n} · {s} → {l}</summary><h3>{esc(notes[i])}</h3><p>Stored review message · {esc(x["reason"])}</p><p>Local checks · {esc(str(local[str(i)]))}</p><table><tr><th style="width:65px">Key</th><th>Original</th><th>Draft</th></tr>')
  marked=set(re.findall(r'p\d+s\d+',x['reason']+str(x.get('findings'))))
  for k,v in a.items():
   cl='focus' if k in marked or not t[k].strip() else ''
   html.append(f'<tr class="{cl}"><td>{k}</td><td>{esc(v)}</td><td>{esc(t[k] or "[blank]")}</td></tr>')
  html.append('</table></details>')
html.append('<h2 id="drops">Anne of Green Gables · chapter openings</h2><p>Rejoin the styled initial to its own word. Compare each corrected source passage with the stored editions before regenerating dependent links.</p>')
book='anne-of-green-gables'
with ZipFile(root.parent/'editions'/(book+'.epub')) as z:
 starts=[t.parent.get_text(strip=False).strip() for f in z.namelist() if f.endswith('html') for t in BeautifulSoup(z.read(f),'html.parser').select('span.dropcap')]
matches=[]
for p in sorted((root/book/'pages').glob('*/en.json')):
 a=lines(read(p))
 for k,v in a.items():
  if not re.match(r'^[A-Z] [A-Z]',v):continue
  text=' '.join(list(a.values())[list(a).index(k):])
  if not any(''.join(text.split())[:25]==''.join(t.split())[:25] for t in starts):continue
  matches.append(int(p.parent.name))
  html.append(f'<details><summary>{matches[-1]} · {k} · {esc(v[:80])}</summary>')
  for lang in ['en','de','es','fr','it']:
   f=p.with_name(lang+'.json')
   if f.exists():html.append(f'<p>{lang} · {esc(lines(read(f))[k])}</p>')
  html.append('</details>')
print('openings',len(starts),len(matches),matches)
html.append('<h2 id="spans">Sparse links</h2><p>151 queued pair checks across 73 pages. These 92 distinct sentence positions have long unlinked runs. A gap is a review signal. It can reflect natural phrasing, a split sentence, missing text or duplicate text.</p>')
examples={
 ('anne-of-green-gables',213,2):'The German question has collapsed to U. Repair the drop cap and check the continuation.',
 ('little-women',500,2):'Italian repeats the foot stamp in the following slot. Retain the action once.',
 ('little-women',522,2):'Italian includes the next sentence about going home. Restore the original key boundaries.',
 ('jungle-book',63,5):'The first half of the Spanish conditional is in the previous slot. Review the whole speech.',
 ('monte-cristo',551,2):'English retains only Would these gentlemen, here. Verify where the rest of the invitation went.',
 ('le-tigri-di-mompracem',165,0):'French moves the following statement about fear into the first slot. Check the subsequent exchange.',
 ('canne-al-vento',198,24):'The German attribution has moved into Grixenda’s speech. Restore the boundary.',
}
for i,((b,n,sid),r) in enumerate(flags.items()):
 pg=root/b/'pages'/f'{n:05}';src=read(root/b/'manifest.json')['source']
 html.append(f'<details><summary>{b} · {n} · sentence {sid+1} · {src} original</summary>')
 if (b,n,sid) in examples:html.append('<h3>'+esc(examples[b,n,sid])+'</h3>')
 for l in [src,*sorted(set(r)-{src})]:
  a=list(lines(read(pg/(l+'.json'))).items())
  html.append('<p>'+l+' · '+' '.join(f'<{"b" if j==sid else "small"}>{k} {esc(v)}</{"b" if j==sid else "small"}>' for j,(k,v) in enumerate(a) if abs(j-sid)<=1)+'</p>')
 html.append('</details>')
Path('index.html').write_text(''.join(html))
c=Counter(map(label,range(len(files))));print(c)
fig,ax=plt.subplots(figsize=(8,3))
for j,(k,n) in enumerate(c.most_common()):
 ax.barh(4-j,n,height=.55,color='#16796d' if k=='Keep' else '#366893')
 ax.text(n+.5,4-j,str(n),va='center',weight='bold')
ax.set_yticks(range(4,-1,-1),[{'Keep':'Likely acceptable','Boundary':'Source split','Displacement':'Shifted or repeated text','Punctuation':'Punctuation or quotes','Wording':'Wording'}[k] for k,n in c.most_common()])
ax.spines[:].set_visible(False);ax.tick_params(length=0,pad=7);ax.set_xticks([]);ax.set_xlim(0,max(c.values())+4)
fig.suptitle('Run 2   /   Primary finding for each of 76 held translations',ha='left',x=.02,weight='bold',fontsize=13)
fig.tight_layout();fig.savefig('findings.png',dpi=140)
