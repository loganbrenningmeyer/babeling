import torch,json,gzip
from api.services.binaryalign_model import _local_aligner
torch.set_num_threads(4)
a=_local_aligner()
assert a.binaryalign.reader is not None
def run(old):
    x,y=old['src'],old['tgt']
    pairs=[];offsets=[]
    for sid,idx in x['sentToWordIds'].items():
        other=y['sentToWordIds'][sid]
        pairs.append(([x['words'][i] for i in idx],[y['words'][i] for i in other]))
        offsets.append((idx,other))
    fw={};bw={}
    for (u,v),(p,q,_) in zip(offsets,a.binaryalign._page_links(pairs,a.reader_threshold,False),strict=True):
        fw.update({str(u[i]):[v[j] for j in js] for i,js in p.items()})
        bw.update({str(v[j]):[u[i] for i in ii] for j,ii in q.items()})
    return dict(src=x,tgt=y,readerAlignmentVersion=5,align=dict(srcToTgt=fw,tgtToSrc=bw))
