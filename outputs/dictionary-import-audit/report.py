from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import json,base64,csv,collections
out=Path(__file__).parent
def read(name):return json.loads((out/(name+'.json')).read_text())
r,idx,dead,sources=map(read,['replay','index','orphans','scan'])
tests=list(csv.DictReader((out/'checks.csv').open()))
assert sum(x['after']=='1' and x['expected']=='keep' for x in tests)==80
assert sum(x['after']=='1' and x['expected']=='exclude' for x in tests)==1
ink='#152841';gray='#61738a';blue='#175fad';teal='#087762';red='#ad4934'
fig=plt.figure(figsize=(10.4,6.7))
def txt(x,y,v,s=11,c=ink,b=False,ha='left'):
 fig.text(x,y,v,fontsize=s,color=c,weight='bold' if b else 'normal',ha=ha,va='center')
txt(.035,.945,'What changes when the importer checks form evidence?',17,ink,True)
txt(.035,.884,'Five reading languages  /  16,722,013 distinct form → lemma links  /  575,741 flagged for review (3.44%)',10.5,gray)
txt(.035,.805,'Selected forms',11,ink,True)
txt(.375,.805,'Rebuild',10,gray,True,'right');txt(.520,.805,'Prototype',10,blue,True,'right')
for i,k in enumerate(['de haben','it avere','en I','fr avoir','fr je','es yo','en went','fr ai','fr suis','es fui']):
 y=.744-.059*i
 a,b,_=r['cases'][k.lower()]
 txt(.035,y,k[:2].upper(),9,gray,True);txt(.085,y,k[3:],12,ink,True)
 ax=fig.add_axes([.173,y-.018,.122,.036]);ax.barh([1,0],[a,b],color=[gray,blue],height=.68);ax.set_ylim(-.5,1.5);ax.set_xlim(0,a);ax.axis('off')
 txt(.375,y,f'{a:,}',11,gray,False,'right');txt(.52,y,f'{b:,}',11,blue,True,'right')
txt(.577,.805,'Targeted regression checks',11,ink,True)
txt(.577,.728,'80 / 80',20,teal,True);txt(.577,.677,'expected links retained',11)
txt(.577,.594,'10 / 11',20,teal,True);txt(.577,.542,'known bad links excluded',11)
txt(.577,.455,'Still wrong',11,red,True)
txt(.577,.401,'Spanish casas → cebra',12)
txt(.577,.328,'Preserved ambiguity',11,teal,True)
txt(.577,.272,'French suis → être and suivre',11)
txt(.577,.222,'Spanish fui → ser and ir',11)
fig.add_artist(plt.Line2D([.035,.965],[.154,.154],color='#d3ddeb'))
txt(.035,.106,'Each row counts distinct linked lemmas on its own scale. Direct headwords are separate and remain available.',9.8,gray)
txt(.035,.06,'Examples were chosen to test specific errors. Fewer links do not establish higher accuracy across the dictionary.',9.8,gray)
fig.savefig(out/'audit.png',dpi=185)
def table(labels,rows):
 return '<table><tr>'+''.join('<th>'+x+'</th>' for x in labels)+'</tr>'+''.join('<tr>'+''.join(f'<td>{x:,}</td>' if type(x)==int else f'<td>{x}</td>' for x in row)+'</tr>' for row in rows)+'</table>'
def sec(title,text):return '<h2>'+title+'</h2>'+text
html="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Dictionary import audit</title>
<style>body{font:16px/1.52 system-ui;color:#152841;max-width:970px;padding:0 22px;margin:3% auto 10%}h1,h2{letter-spacing:-.025em;line-height:1.16}h2{margin-top:2em;border-top:1px solid #b0c4da;padding-top:1em}h3{margin-bottom:5px}p{margin:.5em 0 1em;max-width:86ch}img{width:100%}table{width:100%;font:14px system-ui;font-variant-numeric:tabular-nums;border-collapse:collapse;display:block;overflow:auto}td,th{border-bottom:1px solid #ccd8e5;padding:8px;text-align:right;min-width:90px}td:first-child,th:first-child{text-align:left;width:35%}th{background:#eef4fa}code{color:#105294}summary{cursor:pointer;color:#105294}li{margin:.6em 0}</style>
<small>BABELING &nbsp; / &nbsp; 12 DECEMBER 2026</small><h1>Dictionary import audit</h1>
<p><b>Keep the current rebuild as a reference.</b> The importer turns everything in <code>forms</code> into the same kind of link, even table labels and editorial instructions. It also discards distinctions between senses and entries. Rebuild the index from source evidence before using it as a trusted lexicon.</p>
<p>The five downloaded archives passed their saved SHA-256 checks. The scan read 21,774,981 records across all editions, including 10,632,198 for English, French, German, Italian and Spanish. Database checks use the complete December 12 rebuild in read-only mode. Neither database nor reader code changed.</p>"""
html+='<img alt="Form link audit" src="data:image/png;base64,'+base64.b64encode((out/'audit.png').read_bytes()).decode()+'">'
html+=sec('1 · Rebuild form links from evidence',"""<p><code>extract_def_forms</code> keeps the lowercased string alone. <code>store_def</code> then discards the record’s language edition, original case, word class, tags and source. The prototype keeps a link if at least one source survives the rules. That protected 50,859 disputed links. The other 575,741 are quarantine candidates, not a count of proven errors. A link with several flags is assigned to the last matching reason in replay order.</p>""")
html+=table(['Quarantine reason','Distinct links'],sorted(r['removed'].items(),key=lambda x:-x[1]))
html+="""<h3>Examples to keep as fixtures</h3><ul>
<li>German edition, French <i>travailler</i>. Both <i>je</i> and <i>travaille</i> have the pronouns label Präsens. Remove subject headers in that table context, keep genuine conjugations. Never discard every record with a pronouns field.</li>
<li>German edition line 2528, French <i>faire</i>. Untagged <i>avoir</i> survives tag-only filtering. The first replay left 287 targets for <i>avoir</i>. Handling untagged auxiliaries and construction fragments left its own lemma.</li>
<li>French edition line 8649 places <i>père</i> on the page for <i>mère</i> through the équiv-pour template. Store counterpart relations separately. English edition line 2294141 gives French <i>ai</i> as a Braille romanization. Preserve that as a script relation.</li>
<li>Italian edition lines 38600 and 113895 label <i>avere</i> and <i>andavo</i> as targets for French <i>ai</i> and English <i>went</i>. The prototype flags foreign targets missing in the reading language but present in Italian. This is circumstantial evidence. Keep the raw record and require corroboration, particularly for homographs.</li>
<li>Italian edition line 69984 explicitly calls <i>casas</i> the plural of Spanish <i>cebra</i>. It survives the prototype. Flag incompatible paradigms and compare other editions before publication. Preserve <i>casa</i> and <i>casar</i>. French <i>je</i> still links to <i>nous</i>, <i>j’</i> and <i>ch’</i>. The residual links need relation types too.</li></ul>"""
html+=sec('2 · Repair links that cannot reach a definition',"""<p>314,769 of 16,722,013 distinct links point to a lemma without an entry in that language. A surface form can still resolve by another path. After checking every direct headword and other link, 253,698 language–form pairs have no definition. Of those, 115,713 have a path to an entry through one more link. A path alone does not prove the meaning.</p>""")
html+=table(['Reading language','All links','Missing target','Forms with no entry','One extra hop possible'],[[l.upper(),idx[l][0]['total'],idx[l][0]['no_target'],dead[l]['no_definition'],dead[l]['via_chain']] for l in idx])
html+="""<p>German <i>computerisierenden → computerisierend → computerisieren</i> is a useful test. Resolve short paths only over compatible morphological relationships with cycle detection and the original path retained. Where no target exists, report the unresolved form instead of silently inventing a lemma. Review Spanish source coverage separately. Only 3,783 of 132,582 unresolved Spanish forms have a second-hop path.</p>"""
html+=sec('3 · Preserve information before merging',"""<ul>
<li><b>Sense hierarchy.</b> <code>extract_def_senses</code> stores only <code>glosses[0]</code>. In 64,152 of 3,948,142 gloss-bearing source senses on definition records, later glosses exist. English dump line 1 loses the more specific definitions of <i>dictionary</i>, repeating its parent gloss. Retain the ordered path and use the specific child with its parent context. Keep examples and tags attached to the original sense.</li>
<li><b>Mixed entries.</b> <code>is_valid_form</code> is all-or-nothing. 17,014 records outside the form-only branch contain explicit form links. Of 17,205 distinct such links, 2,448 are absent even after other sources contribute. Some are wrong or non-inflection relations. Parse each sense independently and keep ordinary definitions alongside typed links. Check Italian <i>telefonino</i> (line 607) and German <i>gefallen</i> (French edition line 507).</li>
<li><b>Spelling and pronunciation.</b> Lowercasing before identity resolution joins <i>Polish</i> and <i>polish</i> in the English noun row. The verb <i>lead</i> has a single /lɛd/ for both coating with metal and guiding. Preserve original spelling, edition, etymology or source record, and pronunciations separately. Index normalized spelling as a lookup alias. Link sound variants to senses when supported. Test import order reversal.</li>
<li><b>Unused evidence.</b> 144,098 examples with translations are reduced to text alone. 5,434,609 source form objects carry IPA fields that <code>extract_def_forms</code> ignores. Other sources can supply the same pronunciations, so this is not a count of missing IPA entries. Save form-specific IPA, regional labels, example translations and citations with provenance.</li>
<li><b>Source artifacts.</b> The Italian edition’s first record for <i>casa</i> stores navigation text as definitions. Flag obvious interface and template fragments, retain for audit, and avoid throwing out an entire edition.</li>
</ul>""")
html+=sec('4 · Release checks',"""<p>Keep the existing staging file and integrity checks. Add a manifest with archive URLs, hashes, importer revision, schema and policy versions, then check expected edition and language counts. Save each proposed link with its source line, tags, relation, and disposition. Separate deterministic parser checks from linguistic review. Compare missing targets, high-degree forms, collapsed gloss paths and conflicting IPA against the previous build. Review samples from retained and quarantined records independently before changing the default. Keep the full source evidence offline and export the validated subset separately.</p>""")
html+='<details><summary>Hand-selected regression cases, 1 = link present</summary>'+table(['Language','Form','Lemma','Goal','Baseline','Prototype'],[list(x.values()) for x in tests])+'</details>'
html+='<p>Method · The in-memory replay reconstructs the distinct link count from source rows and checks selected forms against SQLite. It does not publish a replacement file. The regression cases were selected during diagnosis. They measure the particular relationships checked, not overall accuracy.</p>'
(out/'audit.html').write_text(html)
