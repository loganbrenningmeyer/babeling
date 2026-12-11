"""Scoped, reviewable changes. Tuple keys are corrected paragraph and sentence offsets."""
from collections import defaultdict
from copy import deepcopy
import gzip
import json
from pathlib import Path
from build import OUT,BASE,read,dump,digest,pane,reverse,checks,sparse
from babeling_nlp.align import Aligner
from binaryalign.tokenization import Segmenter
from repair_catalog import CHECKPOINT,TranslationResponsePayload as Edition,source_request,pair_request,structurally_valid
from api.schemas.align import AlignResponse
from functools import lru_cache

# A list of two or more target strings scores the corresponding old clauses separately.
edits={
 ('faust',89,'it'):{
 (10,1):'«Non avete visto', (10,2):'che ho abbassato gli occhi?»',
 (11,0):'FAUST.', (11,1):'«E mi perdoni la libertà che mi sono preso?',
 (11,2):'Quella sfrontatezza che ho osato quando sei uscita poco fa dal duomo?»',
 (12,0):'MARGHERITA.', (12,1):['«Ero sconvolta, non mi era mai successo;', 'nessuno avrebbe potuto dir nulla di male sul mio conto.'],
 (12,2):'Ah, pensai, avrà forse visto nel tuo comportamento', (12,3):'qualcosa di sfrontato, di sconveniente?',
 (12,4):'Sembrava che gli fosse venuta lì per lì la voglia di fare senz’altro la corte proprio a quella ragazza.'},
 ('faust',124,'es'):{
 (2,0):'«Me invade un estremecimiento olvidado hace mucho; me invade toda la miseria de la humanidad. Aquí vive, tras este húmedo muro, y su crimen fue un buen delirio. ¡Vacilas en ir a verla!',
 (2,1):'¡Temes volver a verla!', (2,6):'«¡Mi madre, la puta, que me mató!',(2,7):'¡Mi padre, el bribón,',
 (2,8):'que me comió!',(2,9):'Mi hermanita pequeña recogió los huesos',
 (2,10):['en un lugar fresco;','allí me convertí en un hermoso pajarillo del bosque;','¡vuela lejos, vuela lejos!»']},
 ('cyrano-de-bergerac',81,'en'):{(1,0):'CHRISTIAN: I…'},
 ('cyrano-de-bergerac',50,'en'):{(29,2):'Some gossips have filled me in…'},
 ('cyrano-de-bergerac',50,'de'):{(29,0):'ROXANE: Unter den Linden auf dem Königsplatz wird geplaudert.',(29,1):'.',(29,2):'Klatschbasen haben mich aufgeklärt…'},
 ('cyrano-de-bergerac',75,'en'):{(22,1):'This… departure… is breaking my heart!',(29,0):'DE GUICHE: You run into him everywhere with one of the cadets…',(29,2):'He searches for the name): this Neu… villen… viller…'},
 ('cyrano-de-bergerac',75,'de'):{(22,1):'Diese… Abreise… macht mich verzweifelt!',(29,2):'Er sucht nach dem Namen): diesem Neu… villen… viller…'},
 ('cyrano-de-bergerac',75,'es'):{(22,1):'¡Esta… partida… me desespera!',(29,2):'busca el nombre): ese Neu… villen… viller…'},
 ('cyrano-de-bergerac',75,'it'):{(22,1):'Questa… partenza… mi dispera!',(29,2):'cercando il nome): quel Neu… villen… viller…'},
 ('i-promessi-sposi',170,'en'):{(0,1):['“Must I say it again?','He knows the world as well as you do, cousin.','Isn’t that so, Father?']},
 ('i-promessi-sposi',170,'de'):{(0,1):['„Soll ich es Euch noch einmal sagen?','Er kennt die Welt ebenso gut wie Ihr, mein Vetter.','Nicht wahr, Pater?']},
 ('i-promessi-sposi',170,'fr'):{(0,1):['« Faut-il que je vous le redise ?','Il connaît le monde aussi bien que vous, mon cousin.','N’est-ce pas, père ?']},
}
# Reviewed bilingual correspondences in the 24 sparse cases, indexed in the old page.
# Spanish null subject "he" and Italian reflexive "si" do not mean "se"/"he".
anchors={
 0:'152-148 153-151 154-152 155-154',1:'200-197 202-196',2:'58-65 61-67 62-69 66-71',
 3:'115-114 117-116 118-117 119-113',4:'159-155 160-156',
 5:'39-46 40-51 40-52 41-47 42-48 43-49 44-50',
 7:'157-166 159-168',8:'157-167 159-169',9:'157-164 159-166',10:'227-248 229-250',
 11:'312-360 314-358 317-363 323-373',12:'292-369 292-370 292-371',13:'347-396 348-394 350-401 351-403 352-404',
 14:'267-282 269-285 271-286 273-288 274-291 276-289 277-290',17:'335-303',
 18:'127-113 128-113 133-118',19:'266-287',22:'56-71 56-72',23:'339-341 340-343 340-344 340-346',
}

@lru_cache(None)
def segmenter(lang):return Segmenter(lang)

def run():
    backbone=next(Path.home().glob('.cache/huggingface/hub/models--microsoft--mdeberta-v3-base/snapshots/*/spm.model')).parent
    model=Aligner(str(backbone),str(CHECKPOINT))
    selected=defaultdict(list)
    scores=read(OUT/'exception-scores.json')
    for idx,r in enumerate(scores):
        for edge in anchors.get(idx,'').split():
            i,j=map(int,edge.split('-'))
            assert i in dict(r['source_tokens']) and j in dict(r['target_tokens'])
            selected[r['book'],r['page'],r['tgt']].append((i,j))
    result={}
    jobs=set(edits)|set(selected)
    for b in read(BASE/'release-selection.json'):
        slug,src=b['id'],b['source']
        if not any(k[0]==slug for k in jobs):continue
        with gzip.open(OUT/(slug+'.jsonl.gz'),'rt') as f:
            for line in f:
                r=json.loads(line);page=r['page']
                for t in b['targets']:
                    key=(slug,page,t)
                    if key not in jobs:continue
                    base=Path(b['bundle'])/'pages'/f'{page:05}'
                    old=read(base/f'{src}-{t}.json')
                    assert digest(old)==r['pairs'][t]['baseline']
                    groups=r['groups'];mapping=[];local=[]
                    for p,seq in enumerate(groups):
                        for s,g in enumerate(seq):
                            local.append((p,s));mapping.extend([len(local)-1]*len(g))
                    merged={**old,**{side:pane(old[side],mapping) for side in ('src','tgt')}}
                    a=deepcopy(merged);source=a['src'];target=a['tgt'];target_ed=deepcopy(r['editions'][t])
                    pairs=set((int(i),j) for i,js in a['align']['srcToTgt'].items() for j in js)
                    pairs.update(selected[key])
                    rewrites=edits.get(key,{})
                    if rewrites:
                        new_words=[];new_spaces=[];new_ids=[];new_pids=[];new_edges=set()
                        old_to_new={}
                        for sid,(p,s) in enumerate(local):
                            si=source['sentToWordIds'][str(sid)]
                            ti=target['sentToWordIds'][str(sid)]
                            start=len(new_words)
                            if (p,s) in rewrites:
                                chunks=rewrites[p,s]
                                if isinstance(chunks,str):chunks=[chunks]
                                groups_si=[si] if len(chunks)==1 else [[i for i in si if old['src']['sentIds'][i]==k] for k in sorted(set(old['src']['sentIds'][i] for i in si))]
                                target_ed['paragraphs'][p]['sentences'][s]['target']=' '.join(chunks)
                                for indices,chunk in zip(groups_si,chunks,strict=True):
                                    sw=[source['words'][i] for i in indices]
                                    tw,ts=segmenter(t).tokenize_with_spaces(chunk)
                                    links,_,_=next(model.binaryalign._page_links([(sw,tw)],model.reader_threshold,False))
                                    new_edges.update((indices[i],len(new_words)+j) for i,js in links.items() for j in js)
                                    new_words.extend(tw);new_spaces.extend(ts);new_spaces[-1]=' '
                                new_spaces[-1]=target['spaces'][ti[-1]]
                            else:
                                for j in ti:
                                    old_to_new[j]=len(new_words)
                                    new_words.append(target['words'][j]);new_spaces.append(target['spaces'][j])
                            new_ids.extend([sid]*(len(new_words)-start));new_pids.extend([p]*(len(new_words)-start))
                        pairs={(i,old_to_new[j]) for i,j in pairs if j in old_to_new}|new_edges
                        bysent=defaultdict(list);bypar=defaultdict(list)
                        for j,(sid,p) in enumerate(zip(new_ids,new_pids)):
                            bysent[str(sid)].append(j);bypar[str(p)].append(j)
                        a['tgt']={**target,'words':new_words,'spaces':new_spaces,'sentIds':new_ids,'parIds':new_pids,'sentToWordIds':bysent,'parToWordIds':bypar}
                    fwd=defaultdict(list);inv=defaultdict(list)
                    for i,j in sorted(pairs):fwd[str(i)].append(j);inv[str(j)].append(i)
                    a['align']={'srcToTgt':fwd,'tgtToSrc':inv}
                    editions={src:Edition.model_validate(r['editions'][src]),t:Edition.model_validate(target_ed)}
                    for l,z,payload in [(src,t,a),(t,src,reverse(a))]:
                        assert structurally_valid(AlignResponse.model_validate(payload),pair_request(editions,(l,z)))
                    issues=checks(source_request(editions[src]),editions[t],src,t)
                    result['/'.join(map(str,key))]=dict(before=digest(merged),payload=a,edition=target_ed,anchors=selected[key],
                        rewritten=list(map(list,rewrites)),flags=sorted(issues),remaining_sparse=sorted(sparse(a)))
    (OUT/'exceptions-final.json').write_text(dump(result))
if __name__=='__main__':run()
