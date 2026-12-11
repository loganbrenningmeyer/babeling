from extract import *
from copy import deepcopy
from functools import lru_cache
from difflib import SequenceMatcher
from binaryalign.tokenization import Segmenter
from babeling_nlp.align import Aligner
from repair_catalog import CHECKPOINT

# Reviewed exact strings, restricted to one edition and one affected paragraph.
EDITS={
 (23,'de'):('Herr Mr. Fogg','Herr Fogg'),
 (24,'it'):('il signor. Fogg','il signor Fogg'),
 (25,'de'):('undurchführbar, Herr Fogg. Fogg','undurchführbar. Herr Fogg'),
 (25,'es'):('impracticable, señor. El señor','impracticable. El señor'),
 (28,'es'):('¿El señor ¡Fogg','¡El señor Fogg'),
 (32,'es'):('El Sr. ¡Fogg','¡El Sr. Fogg'),
 (34,'en'):('from Mrs.’s own lips, Aouda, who','from Mrs. Aouda’s own lips, and she'),
 (35,'es'):('«Ahora, el señor ¿Fogg','«Ahora —prosiguió Fix—, ¿el señor Fogg'),
 (36,'en'):('Mrs. Mrs. Aouda','Mrs. Aouda'),
 (37,'en'):('Mr. Mrs. Aouda','Mr. Fogg, Mrs. Aouda'),
 (38,'es'):('Quisiera saber si el señor ¡Fogg','¡Quisiera saber si el señor Fogg'),
 (39,'de'):('Herr. Fogg','Herr Fogg'),
 (39,'it'):('Signor. Fogg','Il signor Fogg'),
 (40,'it'):('Signor. Fogg','Il signor Fogg'),
 (41,'it'):('Signor. Fogg','Il signor Fogg'),
 (44,'it'):('Sig.ra. Aouda','La signora Aouda'),
 (46,'es'):('El señor ¡Fogg','¡El señor Fogg'),
 (62,'fr'):('! Un Rodríguez','Un Rodríguez'),
 (70,'it'):('«¿A che scopo','«A che scopo'),
}
# Reviewed word offsets when the lexical vote assigned a quote or phrase to the wrong side.
OVERRIDES={(6,'fr'):120,(15,'fr'):288,(18,'en'):222,(18,'fr'):225,(18,'it'):202}
segment=lru_cache(None)(Segmenter)
@lru_cache(None)
def aligner():
    modelpath=next(Path.home().glob('.cache/huggingface/hub/models--microsoft--mdeberta-v3-base/snapshots/*/spm.model')).parent
    return Aligner(str(modelpath),str(CHECKPOINT))
def rebuild(p,bounds,txt,changes,lang):
    # Use the database's exact separators, including zero-width sentence joins.
    q={k:[] for k in ('words','spaces','sentIds','parIds')}
    for k in ('sentToWordIds','sentToParIds','parToWordIds','parToSentIds'):q[k]={}
    ed=[];mapping={};changed=set();newpars=[]
    for pid,para in enumerate(txt.split('\n\n')):
        ix=p['parToWordIds'][str(pid)]
        chars=[n for n,c in enumerate(para) if not c.isspace()]
        assert flat(para)==''.join(flat(p['words'][i]) for i in ix)
        slices=[];off=0
        for i in ix:
            if i in bounds:slices.append((i,chars[off] if off else 0))
            off+=len(flat(p['words'][i]))
        slices.append((ix[-1]+1,len(para)))
        actual=[];sentences=[];bypar=[];sids=[]
        for (i,u),(j,v) in zip(slices,slices[1:]):
            sid=len(q['sentToParIds']);raw=para[u:v];new=raw
            for key,(old,repl) in changes.items():
                if old in new:
                    assert new.count(old)==1 and key not in changed,(key,raw)
                    changed.add(key);new=new.replace(old,repl)
            words=p['words'][i:j];spaces=p['spaces'][i:j];start=len(q['words'])
            if new!=raw:
                nw,ns=segment(lang).tokenize_with_spaces(new.strip());ns[-1]=spaces[-1]
                for block in SequenceMatcher(None,words,nw,autojunk=False).get_matching_blocks():
                    for z in range(block.size):mapping[i+block.a+z]=start+block.b+z
                words,spaces=nw,ns
            else:mapping.update((z,start+z-i) for z in range(i,j))
            ids=list(range(start,start+len(words)));sids.append(sid)
            q['words'].extend(words);q['spaces'].extend(spaces);q['sentIds'].extend([sid]*len(ids));q['parIds'].extend([pid]*len(ids));bypar.extend(ids)
            q['sentToWordIds'][str(sid)]=ids;q['sentToParIds'][str(sid)]=pid
            actual.append(new);sentences.append(dict(sent_id=len(sentences),target=new.strip()))
        newpars.append(''.join(actual));ed.append(dict(par_id=pid,sentences=sentences))
        q['parToSentIds'][str(pid)]=sids;q['parToWordIds'][str(pid)]=bypar
    assert changed==set(changes),(lang,changed,set(changes)-changed)
    return q,Edition.model_validate(dict(paragraphs=ed)),mapping,'\n\n'.join(newpars)
def links(a):return {(int(i),j) for i,js in a['align']['srcToTgt'].items() for j in js}
def maps(edges):
    f=defaultdict(list);b=defaultdict(list)
    for i,j in sorted(edges):f[str(i)].append(j);b[str(j)].append(i)
    return dict(srcToTgt=dict(f),tgtToSrc=dict(b))
def main():
    events=read(D/'events.json');props=read(D/'proposals.json');stats=Counter(); issues=[];receipts=[]
    with gzip.open(D/'targeted.tmp','wt') as f:
        for line in gzip.open(D/'baseline.jsonl.gz','rt'):
            r=json.loads(line);src=r['source'];rec={k:r[k] for k in ('book','source','page','reader_page','ks')};rec['pairs']={}
            for t,a in r['pairs'].items():
                s,p=a['src'],a['tgt'];bs,bt=starts(s),starts(p);edits={};touch=set()
                for k in r['ks']:
                    e=events[k];i=pos(s,e,(e['wanted'] or e['cuts'])[0]);sid=s['sentIds'][i]
                    if (k,t) in EDITS:edits[k]=EDITS[k,t]
                    if e['wanted']:
                        if e['cuts']:
                            wrong=pos(s,e,e['cuts'][0]);bs.remove(wrong);bt.remove(p['sentToWordIds'][str(s['sentIds'][wrong])][0])
                        j=OVERRIDES.get((k,t),props[str(k)][t]['j']);bs.add(i);bt.add(j)
                        touch.update([i-1,i])
                    else:
                        bs.remove(i);bt.remove(p['sentToWordIds'][str(sid)][0]);touch.add(i)
                sp,se,sm,stext=rebuild(s,bs,r['texts'][src],{},src);tp,te,tm,ttext=rebuild(p,bt,r['texts'][t],edits,t)
                assert stext==r['texts'][src]
                old=links(a);mapped={(i,tm[j]) for i,j in old if j in tm}
                edges={(i,j) for i,j in mapped if sp['sentIds'][i]==tp['sentIds'][j]}
                dropped=mapped-edges
                stats['removed_cross_links']+=len(dropped)
                siold={i for i,j in old};tjold={tm[j] for i,j in old if j in tm}
                for sid in sorted({sp['sentIds'][i] for i in touch}):
                    si=sp['sentToWordIds'][str(sid)];ti=tp['sentToWordIds'][str(sid)]
                    livei={i for i,j in edges};livej={j for i,j in edges}
                    # Rescue links only for unanchored words in the reviewed passage.
                    wi=[sp['words'][i] for i in si];wt=[tp['words'][j] for j in ti]
                    if not any(any(c.isalpha() for c in w) and i not in livei for i,w in zip(si,wi)) and not any(any(c.isalpha() for c in w) and j not in livej for j,w in zip(ti,wt)):continue
                    model=aligner();hits,_,_=next(model.binaryalign._page_links([(wi,wt)],model.reader_threshold,False));stats['scored_slots']+=1
                    added={(si[x],ti[y]) for x,ys in hits.items() for y in ys if (si[x] not in livei or ti[y] not in livej) and any(c.isalnum() for c in wi[x]) and any(c.isalnum() for c in wt[y])}
                    edges.update(added);stats['new_links']+=len(added)
                new={**a,'src':sp,'tgt':tp,'align':maps(edges)}
                before={};after={src:se,t:te}
                for lang,side in [(src,s),(t,p)]:before[lang]=rebuild(side,starts(side),r['texts'][lang],{},lang)[1]
                flags=checks(source_request(se),te,src,t)-checks(source_request(before[src]),before[t],src,t)
                prev=sparse(a);extra=sparse(new)-{(side,i if side=='src' else tm.get(i)) for side,i in prev}
                if flags or extra:issues.append(dict(book=r['book'],page=r['page'],lang=t,flags=sorted(flags),sparse=sorted(extra)))
                for x,y,z in [(src,t,new),(t,src,reverse(new))]:
                    for value in (z,saved_reader_alignment(z,x,y)):
                        assert structurally_valid(AlignResponse.model_validate(value),pair_request(after,(x,y))),(r['ks'],t)
                rec['pairs'][t]=dict(before=digest(a),before_reverse=digest(reverse(a)),after=digest(new),before_text=digest(r['texts'][t]),source_text=digest(stext),text=ttext,payload=new)
            f.write(dump(rec)+'\n');f.flush();print(r['book'],r['page'],flush=True)
    (D/'targeted.tmp').replace(D/'targeted.jsonl.gz')
    (D/'issues.json').write_text(dump(issues));(D/'stats.json').write_text(dump(stats))
if __name__=='__main__':main()
