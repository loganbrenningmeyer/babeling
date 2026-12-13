from check import *
import repair_catalog as r
for i in [2,8,11,13,14,18,24,31,32]:
 b,n,s,l,pg,x=case(files[i]);req=r.source_request(r.TranslationResponsePayload.model_validate(read(pg/(s+'.json'))))
 print(i,str(x['findings'])[:74], r.sentence_repair_scope(req,r.TranslationResponsePayload.model_validate(x['draft']),{int(k):v for k,v in x['findings'].items()}))
