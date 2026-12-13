import json,sys,itertools,modal
from pathlib import Path
from api.modal_worker import ALIGN_APP
from api.schemas.align import AlignRequest, ModelAlignment
from api.services.aligner import reader_alignment
p=Path(__file__).parent
assert ALIGN_APP=='babeling-align-pilot-06-251-t4'
local=sys.argv[1]=='local'
if local:
    from api.services.binaryalign_model import align_locally
    run=align_locally
else:
    worker=modal.Cls.from_name(ALIGN_APP,'AlignService',environment_name='main')()
    def run(req):return ModelAlignment.model_validate(worker.align.remote(req.model_dump()))
texts=dict(en='Members vote.',es='Los miembros votan.',fr='Les membres votent.',it='I membri votano.',de='Die Mitglieder stimmen ab.')
out={}
for l,r in itertools.permutations(texts,2):
    req=AlignRequest(src_lang=l,tgt_lang=r,paragraphs=[dict(par_id=0,sentences=[dict(sent_id=0,source=texts[l],target=texts[r])])])
    model=run(req)
    assert model.reader_model=='pilot-06-251-v1'
    res=reader_alignment(req,model)
    assert res.reader_alignment_version==5
    out[l+'-'+r]=res.model_dump(mode='json',by_alias=True)
    if l=='en' and r=='es':
        print(model.reader_model,res.align,flush=True)
        assert 1 in res.align.src_to_tgt[0]
req=AlignRequest(src_lang="en",tgt_lang="es",paragraphs=[dict(par_id=0,sentences=[dict(sent_id=0,source="Members vote",target="Los miembros votan")])])
plain=reader_alignment(req,run(req))
print("Without punctuation",plain.align,flush=True)
out["plain"]=plain.model_dump(mode="json",by_alias=True)
(p/(sys.argv[1]+'.json')).write_text(json.dumps(out,ensure_ascii=False),encoding='utf8')
if not local:
    ref=json.loads((p/'local.json').read_text(encoding='utf8'))
    diff=[k for k in out if out[k]!=ref[k]]
    print('differences',diff)
    assert not diff
