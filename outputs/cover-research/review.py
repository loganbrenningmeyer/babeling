from pathlib import Path
import json, markdown, shutil, re
from html import escape
root=Path('../../apps/web/public/catalog-covers')
m=json.loads((root/'manifest.json').read_text())
ids=Path('ids').read_text().split()
groups=['french']*3+['spanish']*3+['german']*2+['spanish']*2+['german','spanish','italian','italian','french','spanish','french','italian','italian','german','french','italian','italian','italian','italian','french','german']
picks={8:'',11:'',2:'',25:'',7:'-10',10:'-113867',24:'-4',14:'-walk',16:'-rodolphe',0:'',15:'',1:'',20:'',5:'-73',4:'',21:''}
notes=[
"Moreau’s scene gives the satire a human face. Trim the caption at the foot.",
"Use the illustrated novella edition. Check the artist’s dates before international release.",
"Doré’s wolf towers over Little Red Riding Hood. Their silhouettes read even at shelf size.",
"Pardo Bazán’s collection. El viajero is illustrated in an 1896 issue, but the scan is watermarked. See the reference below.",
"Quiroga’s collection. The 1909 story illustration is promising. Locate the original periodical scan before use.",
"Ripley’s jungle plates have an excellent vertical composition. US only for now, given the artist’s 1969 death.",
"The small red label is authentic. Keep it until an edition plate with clear rights turns up.",
"Charlotte sharing bread, with Werther at the door. The composition survives a narrow crop.",
"Doré’s windmill scene is unmistakable. Keep the rider and broken lance in frame.",
"Keep the turquoise wrapper and its small illustration pending a documented alternative.",
"Delacroix’s flying figure has a clearer silhouette than Redon’s dark painting and a direct edition credit.",
"Bilibin’s 1911 costume design depicts the Comendador in this play. Use only if stage art fits your selection criteria.",
"The library marks make this a priority. No cleared illustrated edition located.",
"The library marks are distracting. A clean wrapper would be a useful interim improvement.",
"The walking couple fits the frame and comes from the novel. The current narrow Mucha poster advertises a stage production.",
"Leloir’s plate is edition-specific. Ribot’s existing CC0 painting is a defensible alternative if you prefer color.",
"Emma and Rodolphe read more clearly together than the busy alternative street scene.",
"Priority for replacement because of the tape and damage. Verify author and edition on similarly titled books.",
"Avoid borrowing modern stage photography. A clean original wrapper is the next option.",
"Retain the deluxe binding. Generic Buddha art could suggest a different subject.",
"The parasol creates a strong diagonal. This plate illustrates Hérodias, one of the three stories.",
"An author portrait printed with the translation. Consider only if you want portraits alongside narrative art.",
"The bare title leaf is a weak thumbnail. Modern illustrated editions need separate permission.",
"Check the specific collection before using art from a similarly titled book.",
"Ferraguti’s red cap makes a vivid focal point. The lantern dance is an especially good second option.",
"Riou’s cavern frames the tiny explorers. The sea monsters are the more dramatic alternative.",
"Highest-priority hold. The library sticker and second title are distracting. Look for an unstickered copy."
]
order=[8,2,24,25,10,7,14,16,0,15,20,1,5,4,21,11,26,12,13,17,18,22,3,9,23,6,19]
statuses=['Shortlist','Review first','Hold']
out="""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Babeling · Illustrated editions</title>
<style>
*{box-sizing:border-box}body{background:#f6f3ed;color:#232921;font:15px/1.5 system-ui;margin:0 auto;padding:3vw;max-width:1390px}h1,h2,h3{font:normal 42px/1.1 Georgia;margin:.35em 0}h2{font-size:30px}h3{font-size:23px}header p,section{max-width:820px}small,figcaption{font:600 11px/1.4 system-ui;text-transform:uppercase;letter-spacing:.09em;color:#506653}a{color:#275c59;text-underline-offset:3px}nav{display:flex;flex-wrap:wrap;gap:9px;margin:22px 0}button{background:none;border:1px solid #a0aa9e;border-radius:20px;font:inherit;padding:6px 14px;cursor:pointer;color:inherit}button.active{background:#254940;color:white}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,350px),1fr));gap:18px}article{background:#fffdf9;border:1px solid #e4ded1;padding:22px;border-radius:10px}article p{font-size:14px}article[data-s="1"] small{color:#994b21}article[data-s="2"] small{color:#746858}div,aside{display:flex;justify-content:center;gap:15px;margin:18px 0}figure{margin:0;width:44%;max-width:152px}figure a{display:block;aspect-ratio:2/3;overflow:hidden;border-radius:3px;box-shadow:1px 2px 6px #0002}img{width:100%;height:100%;object-fit:cover}figcaption{text-align:center;margin-top:7px}aside{flex-wrap:wrap;justify-content:start;gap:6px}aside img{height:78px;width:auto;max-width:106px;object-fit:contain}section{margin:45px auto;overflow-wrap:anywhere}section h1{font-size:31px}section h2{font-size:23px;margin-top:1.4em}section img{max-height:250px;object-fit:contain}section table{display:block;overflow:auto}td,th{vertical-align:top;text-align:left;padding:8px;border-bottom:1px solid #ccc}summary{cursor:pointer}footer{margin-top:40px;border-top:1px solid #bbb}body.compact figure{max-width:65px}body.compact main{grid-template-columns:repeat(auto-fit,minmax(245px,1fr))}body.compact article{padding:12px}body.compact h3{font-size:19px}body.compact article p,body.compact details,body.compact article>a{display:none}
</style><header id=top><small>Babeling &nbsp; / &nbsp; Catalog study &nbsp; / &nbsp; December 2026</small><h1>Illustrated editions</h1>
<p>Compare the current covers with art published for each book. Click an image for the full scan. Frames simulate the shelf’s 2:3 crop. Alternate plates appear below each recommendation.</p>
<p>Shortlisted works have strong historical or open-license evidence. Review flags indicate limits on territory, source, or subject. Holds have no verified replacement. See the <a href="#sources">source notes</a> before publishing.</p></header>
<nav>"""
for j,t in enumerate(['All titles']+statuses):
 out+=f'<button class="{"active" if not j else ""}" onclick="filterCards(this,{j-1})">{t}</button>'
out+='''<button onclick="this.classList.toggle('active');document.body.classList.toggle('compact')">Shelf size</button></nav><main>'''
Path('current').mkdir(exist_ok=True)
for i in order:
 k=ids[i];lang=groups[i];v=m[k];title=escape(v['title']);current='current/'+k+'.webp';shutil.copyfile(root/(k+'.webp'),current)
 files=sorted(str(p) for p in Path(lang).glob(k+'*') if p.suffix in ['.jpg','.png','.webp'])
 pick=next((f for f in files if Path(f).stem==k+picks.get(i,'?')),None)
 s=2 if not pick else 1 if i in (1,4,5,11,21) else 0
 target=lang if i in (12,13,17,18,22,23) else 'ref-'+k
 out+=f'<article data-s="{s}"><small>{statuses[s]} &nbsp; / &nbsp; {lang}</small><h3>{title}</h3><div>'
 for f,l,z in [(current,'Current',1),(pick,'Candidate',{0:1.22,5:1.31,10:1.12,21:1.35}.get(i,1))]:
  if f:out+=f'<figure><a href="{f}" target="_blank"><img style="transform:scale({z});transform-origin:center {"top" if i in (0,10) and z>1 else "center"}" src="{f}" alt="{title} {l}"></a><figcaption>{l}</figcaption></figure>'
 out+=f'</div><p>{notes[i]}</p><a href="#{target}">Source notes</a> · <a href="{v["source"]}">Current source</a>'
 alts=[f for f in files if f!=pick]
 if alts:out+='<details><summary>Other scans and references</summary><aside>'+''.join(f'<a href="{f}" target="_blank"><img loading=lazy title="{f}" alt="{f}" src="{f}"></a>' for f in alts)+'</aside></details>'
 out+='</article>'
out+='''</main><footer id=sources><h2>Source notes</h2><p><a href="#french">French</a> · <a href="#spanish">Spanish</a> · <a href="#german">German</a> · <a href="#italian">Italian</a></p><p>Screened for commercial reuse as of December 2026. <a href="https://cspd.law.duke.edu/publicdomainday/2026">US publication through 1930</a> and the <a href="https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=LEGISSUM%3Al26032">ordinary EU term of life plus 70 years</a> are separate checks. Longer local terms, newer editions and archive conditions may apply. These are research recommendations, not worldwide clearance.</p>'''
for lang in dict.fromkeys(groups):
 f=Path(lang+'/findings.md')
 if f.exists():
  html=markdown.markdown(f.read_text(),extensions=['tables','fenced_code','sane_lists'])
  html=re.sub(r'(href|src)="(?!http|#)(?:\./)?',rf'\1="{lang}/',html)
  anchors=iter(dict(french=[25,2,16,0,20,14,1],german=[7,10,26,6,19],spanish=[8,15,11,5,4,3,9],italian=[24,21])[lang])
  html=re.sub('<h2>',lambda _: '<h2 id="ref-'+ids[next(anchors,12)]+'">',html)
  out+=f'<section id="{lang}"><a href="#top">↑ Back to covers</a>'+html+'</section>'
Path('index.html').write_text(out+'''</footer><script>function filterCards(b,n){document.querySelectorAll('nav button:not(:last-child)').forEach(x=>x.classList.toggle('active',x===b));document.querySelectorAll('article').forEach(x=>x.hidden=n>=0&&+x.dataset.s!==n)}</script></html>''')
