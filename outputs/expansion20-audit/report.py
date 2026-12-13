from span import *
from html import escape as esc
import matplotlib.pyplot as plt
notes="""Fix|p4s4|The German starts mid-clause. Restore the professor’s request and its addressees.
Keep|p7s1|The German possessive is plausible. The objection does not establish an error. Avoid introducing a named owner without stronger evidence.
Fix|p9s6|English shifted across several sentences into the next paragraph. Rebuild the affected passage, including the empty p10s2.
Keep|p4s1|The source quotes a proverb in another language and identifies it as such. Preserve the quotation. Check the German attribution separately.
Keep|p2s4|The source asks where they are going twice. Preserve the repetition.
Fix|p10s1|Close the first Spanish exclamation before the next one.
Keep|p1s10|The source repeats comme c’est simple. Preserve both occurrences.
Keep|p14s2|The referent is a brooch. French avec can stand alone here. The verifier incorrectly assumes a man.
Fix|p8s3|The Spanish opener ¡ was split off. Bind it to the following sentence and remap the page. Do not insert ¡ into French.
Keep|p12s2|Two separate exclamations occur in the source, one already in Spanish.
Fix|p1s21|Use Courage! or Take heart! for Coraggio! to distinguish it from the preceding keep it up.
Fix|p1s2|The heading splits XX. and JAHRHUNDERTS. Keep the heading together or redistribute the Spanish without an empty key.
Fix|p11s1|Restore both Spanish question marks and the closing quote.
Fix|p7s1|Question and soup-pot narration displaced. Rebuild through the blank p13s1.
Fix|p9s1|The judge passage has been replaced by the next passage about the priest. Rebuild the affected range.
Fix|p1s5|The speaker continues. Keep the outer speech open and distinguish the embedded thought.
Fix|p1s7|The Italian closes the outer frame immediately after the shepherd. Preserve the nested quotation and continuing narration.
Keep|p14s4|Reading an extract aloud is consistent with the newspaper scene.
Fix|p8s3|The clue list can stay quoted. Move Sir Henry’s attribution back from p8s2 into its own slot and check consistency with the next page.
Keep|p8s2|Short-bladed scissors is translated naturally. The verifier itself concludes there is no coverage error.
Fix|p3s1|Restore question punctuation here and in p8s1.
Fix|p3s2|Delete the duplicate Mein Junge hier before James.
Keep|p4s1|The surrounding Italian uses lui. He asked is supported by context.
Fix|p11s1|Remove the extra mention of twelve children from the first sentence. Preserve it in the following sentence.
Fix|p13s2|The Spanish passage is shifted into the preceding slots, leaving p15s1 blank.
Fix|p9s1|V. is an abbreviation. Rejoin the question and remove the repeated subject.
Fix|p7s2|The English speech is in the preceding slot. Only a printed line number remains here.
Fix|p6s1|The Italian duplicates the following long passage. Remove the spillover and printed numbers.
Fix|p2s4|Ma perché introduces the answer. Use Pero porque or Pues porque rather than repeating the question.
Keep|p8s3|This is the cipher. Preserve the letter sequence.
Keep|p8s3|This is the cipher. Preserve the letter sequence.
Fix|p16s1|Restore the Stromboli reply to its correct slot and correct the shifted continuation through p17s6.
Fix|p1s2|Italian absorbs subsequent dialogue, leaving p1s8 blank. Rebuild the affected paragraph.""".splitlines()
html=['''<!doctype html><meta charset=utf-8><title>Run 1 · Review</title><style>body{font:16px/1.5 system-ui;max-width:1100px;margin:40px auto;padding:0 20px;color:#18354b}details{border-top:1px solid #bbb;padding:12px}summary{cursor:pointer;font-weight:600}td{padding:8px;vertical-align:top;border-bottom:1px solid #ddd}table{width:100%;table-layout:fixed}td:first-child{width:65px}tr.focus{background:#fff0ce}</style><h1>Run 1 · Manual review</h1><p>Fix means I recommend editing the stored draft or its source boundaries. Keep means the cited objection alone does not justify a rewrite. Neither clears a book for publication. Expand for the source and held draft. The highlighted sentence is the starting point for review.</p>''']
def add(b,n,s,l,a,t,action,key,reason):
 html.append(f'<details><summary>{action} · {b} · page {n} · {s} → {l}</summary><p>{esc(reason)}</p><table>')
 for k,v in a.items():html.append(f'<tr class="{"focus" if key==k else ""}"><td>{k}</td><td>{esc(v)}</td><td>{esc(t.get(k) or "[empty]")}</td></tr>')
 html.append('</table></details>')
for f,line in zip(files,notes,strict=True):
 b,n,s,l,p,x=case(f);add(b,n,s,l,lines(read(p/(s+'.json'))),lines(x['draft']),*line.split('|'))
p=root/'trois-contes/pages/00125'
add('trois-contes',125,'fr','de',lines(read(p/'fr.json')),lines(read(p/'de.json')),'Fix','p2s1','The saved German omits the dance around the table. Restore that passage and avoid a comma after Komm! in the proposed correction.')
html.append('<h2>Pending alignment checks</h2><p>These are candidates, not confirmed defects. Each row combines all flagged pairs for the same page and sentence. Numbers below are one-based global sentence positions.</p>')
for (b,n,i),r in flags.items():
 html.append(f'<details><summary>{b} · page {n} · sentence {i+1}</summary>'+''.join(f'<p><b>{l}</b> {esc(v)}</p>' for l,v in r.items())+'</details>')
Path('review.html').write_text(''.join(html))
print(Counter(x.split('|')[0] for x in notes))
counts=Counter(f.parents[1].name for f in files);print(sum(counts.values()))
f,a=plt.subplots(figsize=(7.8,2.4));f.subplots_adjust(left=.26,right=.94,top=.74,bottom=.23)
f.text(.045,.84,'Run 1  ·  What is holding up release?',fontsize=14,weight='bold')
for y,ns,labels,colors in [(1,[5,14,1],['5 ready','14 translation holds','1'],['#17796f','#c35b38','#524677']),(0,[22,11],['22 fix','11 keep'],['#c35b38','#17796f'])]:
 start=0
 for num,label,color in zip(ns,labels,colors):
  w=num/sum(ns);a.barh(y,w,left=start,height=.65,color=color);a.text(start+w/2,y,label,ha='center',va='center',color='white',weight='bold',fontsize=10);start+=w
a.set_yticks([1,0],['20 books','33 held drafts']);a.set_xticks([]);a.tick_params(length=0);a.spines[:].set_visible(False)
f.text(.045,.065,'Purple = final alignment review. Draft decisions cover only the cited issue. Ready means pipeline complete.',fontsize=9)
f.savefig('holds.png',dpi=160,bbox_inches='tight')
