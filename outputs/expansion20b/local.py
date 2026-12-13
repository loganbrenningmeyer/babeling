from check import *
import repair_catalog as r, catalog_translation_validation as v
from collections import Counter
result={}
for i,f in enumerate(files):
 b,n,s,l,pg,x=case(f)
 req=r.source_request(r.TranslationResponsePayload.model_validate(read(pg/(s+'.json'))))
 d=r.TranslationResponsePayload.model_validate(x['draft'])
 result[i]=[r.alignment_issue(req,d),v.coverage_errors(req,d,s,l)]
Path('local.json').write_text(json.dumps(result,ensure_ascii=False))
print([i for i,(a,b) in result.items() if a],[i for i,(a,b) in result.items() if b])
