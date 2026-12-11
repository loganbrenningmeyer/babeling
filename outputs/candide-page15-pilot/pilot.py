"""Run from the repository root using the catalog environment and the local model cache."""
import json
import os
from itertools import accumulate
from pathlib import Path
from time import perf_counter
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["TRANSFORMERS_OFFLINE"]="1"
os.environ["DEFINITIONS_DB_PATH"]=str(Path("data/definitions.sqlite").resolve())
from repair_catalog import (CHECKPOINT, TranslationResponsePayload, compact, local_score_worker,
                            structurally_valid, alignment_findings, pair_request)
from api.services.translation_pipeline import build_translation_request, alignment_issue
from api.schemas.align import AlignResponse
from catalog_translation_validation import coverage_errors

out = Path(__file__).resolve().parent
root = Path("work/catalog-parser-backfill-v2/bundles/candide")
page = root/"pages/00015"
def read(path): return json.loads(path.read_text())
def write(name,value): (out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2))

def run():
    layout = next(p for p in read(root/"layout.json")["pages"] if p["catalog_pages"]==[15])
    src = build_translation_request("\n\n".join(b["text"] for b in layout["blocks"] if b["type"]=="text"),"fr")
    old=read(page/"fr.json")["paragraphs"]
    groups=[]
    for p,prior in zip(src.paragraphs,old,strict=True):
        orig=[s["target"] for s in prior["sentences"]]
        new=[s.source for s in p.sentences]
        assert compact("".join(orig))==compact("".join(new))
        ends=list(accumulate(len(compact(s)) for s in orig))
        begin=0
        ranges=[]
        for end in accumulate(len(compact(s)) for s in new):
            last=ends.index(end)+1
            ranges.append(list(range(begin,last)))
            begin=last
        groups.append(ranges)
    editions={}
    for lang in ("fr","en","es","de","it"):
        paragraphs=[]
        for p,orig,ranges in zip(src.paragraphs,read(page/(lang+".json"))["paragraphs"],groups,strict=True):
            slots=orig["sentences"]
            sentences=[]
            for sent,indices in zip(p.sentences,ranges,strict=True):
                string=" ".join(slots[i]["target"] for i in indices)
                sentences.append(dict(sent_id=sent.sent_id,target=sent.source if lang=="fr" else string))
            if lang!="fr":
                assert " ".join(s["target"] for s in sentences)==" ".join(s["target"] for s in slots)
            paragraphs.append(dict(par_id=p.par_id,sentences=sentences))
        editions[lang]=TranslationResponsePayload.model_validate(dict(paragraphs=paragraphs))
        write(lang+".json",dict(paragraphs=paragraphs))
    report=dict(old_slots=sum(len(g) for ranges in groups for g in ranges),new_slots=sum(map(len,groups)), groups=groups,pairs={})
    backbone=next(p.parent for p in Path.home().glob(".cache/huggingface/hub/models--microsoft--mdeberta-v3-base/snapshots/*/spm.model"))
    with local_score_worker(str(backbone),CHECKPOINT) as score:
        for lang in ("en","es","de","it"):
            req=pair_request(editions,("fr",lang))
            tick=perf_counter()
            al=score(req)
            print(lang,"scored",round(perf_counter()-tick,1),flush=True)
            direct=al.model_dump(by_alias=True)
            rev={**direct,"src":direct["tgt"],"tgt":direct["src"],"align":{"srcToTgt":direct["align"]["tgtToSrc"],"tgtToSrc":direct["align"]["srcToTgt"]}}
            assert structurally_valid(al,req)
            assert structurally_valid(AlignResponse.model_validate(rev),pair_request(editions,(lang,"fr")))
            old_al=AlignResponse.model_validate(read(page/f"fr-{lang}.json"))
            assert al.src.words==old_al.src.words and al.tgt.words==old_al.tgt.words
            idx=al.src.words.index("formaient")
            sid=al.src.sent_ids[idx]
            assert sid==al.src.sent_ids[al.src.words.index("trompettes")]==al.src.sent_ids[al.src.words.index("enfer")]
            assert sid!=al.src.sent_ids[al.src.words.index("armées")]
            links=lambda x:{(i,j) for i,js in x.align.src_to_tgt.items() for j in js}
            before,after=links(old_al),links(al)
            issues=coverage_errors(src,editions[lang],"fr",lang)
            assert alignment_issue(src,editions[lang]) is None
            report["pairs"][lang]=dict(coverage=issues,sparse=[vars(f) for f in alignment_findings(al,req)],old_links=len(before),new_links=len(after),added=len(after-before),removed=len(before-after),verb_links=[al.tgt.words[j] for j in al.align.src_to_tgt.get(idx,[])],target_span=" ".join(al.tgt.words[j] for j in al.tgt.sent_to_word_ids[sid]),stable_spaces=(al.src.spaces==old_al.src.spaces and al.tgt.spaces==old_al.tgt.spaces),version=al.reader_alignment_version)
            write(f"fr-{lang}.json",direct)
            write(f"{lang}-fr.json",rev)
            write("checks.json",report)
if __name__=="__main__":
    run()
