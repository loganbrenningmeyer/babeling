"""Build a baseline-pinned supplement using only the isolated reader restore."""
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from build import BASE, Edition, digest, dump, pair_request, read, reverse, sparse, structurally_valid, AlignResponse
from build import checks, source_request
from api.services.aligner import saved_reader_alignment
from database import connect
from scan import out, flat
from psycopg.types.json import Jsonb

def starts(pane):
    return {v[0] for v in pane['sentToWordIds'].values()}

def partition(side, boundaries, paragraphs):
    pane = {**side, 'sentIds': [], 'sentToWordIds': {}, 'parToSentIds': {}, 'sentToParIds': {}}
    result = []
    sid = -1
    for pid, paragraph in enumerate(paragraphs):
        ids = side['parToWordIds'][str(pid)]
        letters = [i for i,c in enumerate(paragraph) if not c.isspace()]
        assert flat(paragraph) == ''.join(flat(side['words'][i]) for i in ids)
        offset = 0
        cuts = [0]
        sids = []
        for i in ids:
            if i in boundaries:
                sid += 1
                sids.append(sid)
                if offset:
                    cuts.append(letters[offset])
                pane['sentToParIds'][str(sid)] = pid
                pane['sentToWordIds'][str(sid)] = []
            pane['sentToWordIds'][str(sid)].append(i)
            pane['sentIds'].append(sid)
            offset += len(flat(side['words'][i]))
        pane['parToSentIds'][str(pid)] = sids
        cuts.append(len(paragraph))
        strings = [paragraph[a:b].strip() for a,b in zip(cuts,cuts[1:])]
        assert ' '.join(strings) == paragraph
        result.append(dict(par_id=pid,sentences=[dict(sent_id=i,target=s) for i,s in enumerate(strings)]))
    return pane, Edition.model_validate(dict(paragraphs=result))

def decision(e, pairs):
    src=next(iter(pairs.values()))['src']
    pid=e['par']
    ids=src['parToWordIds'][str(pid)]
    pos=0
    edges={}
    for i in ids:
        edges[pos]=i
        pos+=len(flat(src['words'][i]))
    join=not e['wanted']
    if not join and e['cuts']:
        return 'misplaced inverted mark',{}
    offset=e['cuts'][0] if join else e['wanted'][0]
    if offset not in edges:
        return 'within source token',{}
    i=edges[offset]
    sid=src['sentIds'][i]
    if join:
        assert i in starts(src)
    elif i in starts(src):
        raise ValueError(e)
    elif src['spaces'][i-1]!=' ':
        return 'source spacing',{}
    changes={'source':i}
    for lang,payload in pairs.items():
        t=payload['tgt']
        ids=t['sentToWordIds'][str(sid)]
        if join:
            j=ids[0]
            if e['kind'].endswith('title'):
                # Flag repeated names or title information at this specific seam.
                left=' '.join(t['words'][k] for k in t['sentToWordIds'][str(sid-1)])
                right=' '.join(t['words'][k] for k in ids)
                names=r'\b(?:Fogg|Aouda|Acerbi|Musatti)\b'
                e.setdefault('seams',{})[lang]=[left[-70:],right[:50]]
                if set(re.findall(names,left,re.I)) & set(re.findall(names,right,re.I)):
                    return 'name repeated across target seam',{}
                if e['kind']=='fr_title':
                    title=e['match'].strip()
                    person={'Mr.':'Fogg','Mrs.':'Aouda'}.get(title)
                    endings={
                        'en':('Mr.', 'Mrs.'),
                        'de':('Herr|Herrn|Mr\s*\.', 'Frau|Mrs\s*\.'),
                        'it':('signor|sig\s*\.|Mr\s*\.', 'signora|sig\.ra|Mrs\s*\.'),
                        'es':('señor|Sr\s*\.', 'señora|Sra\s*\.'),
                    }
                    suffix=endings[lang][title=='Mrs.']
                    if lang=='en':suffix=re.escape(suffix)
                    if not person or not re.search(r'\b(?:'+suffix+r')$',left,re.I) or not re.match(person+r'\b',right):
                        return 'target title and name do not meet cleanly',{}
        else:
            mark='?' if e['kind']=='es_turn' else '!'
            links=[(a,b) for a in src['sentToWordIds'][str(sid)] for b in payload['align']['srcToTgt'].get(str(a),[])]
            valid=[]
            for j in ids[1:]:
                if t['spaces'][j-1]!=' ' or not t['words'][j-1].endswith(mark):
                    continue
                if any((a<i)!=(b<j) for a,b in links):
                    continue
                anchored={a<i for a,b in links if any(c.isalpha() for c in src['words'][a]) and any(c.isalpha() for c in t['words'][b])}
                if len(anchored)==2:
                    valid.append(j)
            if len(valid)!=1:
                return 'no unique four-target anchored cut',{}
            j=valid[0]
        changes[lang]=j
    return ('join' if join else 'split'),changes

def main():
    events=defaultdict(lambda:defaultdict(list))
    for e in read(out/'events.json'):
        if e['flag']:events[e['book']][e['page']].append(e)
    decisions=[]
    archive=out/'supplement.jsonl.gz'
    with gzip.open(archive.with_suffix('.tmp'),'wt') as stream, connect() as db:
        for book in read(BASE/'release-selection.json'):
            slug,src=book['id'],book['source']
            if slug not in events:continue
            docs=read(BASE/'receipts'/(slug+'.json'))['documents']
            pages=[n for p in read(Path(book['bundle'])/'layout.json')['pages'] for n in (p['catalog_pages'] or [None])]
            for page, items in events[slug].items():
                n=pages.index(page)+1
                rows=db.execute('select v.id,v.src_lang,v.tgt_lang,v.alignment_data,v.translated_text from page_translations v join document_pages p on p.id=v.document_page_id where p.document_id=any(%s) and p.page_number=%s',(list(docs.values()),n)).fetchall()
                assert len(rows)==8
                pairs={t:a for _,s,t,a,_ in rows if s==src}
                texts={t:txt.split('\n\n') for _,s,t,a,txt in rows}
                boundaries={l:starts(a['tgt']) for l,a in pairs.items()}
                boundaries['source']=starts(next(iter(pairs.values()))['src'])
                applied=[]
                for e in items:
                    result,changes=decision(e,pairs)
                    receipt={**e,'decision':result}
                    decisions.append(receipt)
                    if not changes:continue
                    for l,i in changes.items():
                        if result=='join':boundaries[l].remove(i)
                        else:boundaries[l].add(i)
                    applied.append(receipt)
                if not applied:continue
                record=dict(book=slug,page=page,reader_page=n,source=src,pairs={})
                pending=[]
                for lang,a in pairs.items():
                    try:
                        sp,se=partition(a['src'],boundaries['source'],texts[src])
                        tp,te=partition(a['tgt'],boundaries[lang],texts[lang])
                    except AssertionError:
                        for e in applied:e['decision']='exact rendered spacing check'
                        break
                    new={**a,'src':sp,'tgt':tp}
                    if sparse(new)-sparse(a):
                        for e in applied:e['decision']='new sparse span on page'
                        break
                    try:
                        _,before_se=partition(a['src'],starts(a['src']),texts[src])
                        _,before_te=partition(a['tgt'],starts(a['tgt']),texts[lang])
                    except AssertionError:
                        for e in applied:e['decision']='baseline spacing check'
                        break
                    findings=checks(source_request(se),te,src,lang)
                    if findings and findings-checks(source_request(before_se),before_te,src,lang):
                        for e in applied:e['decision']='catalog translation validation'
                        break
                    ed={src:se,lang:te}
                    for s,t,p in [(src,lang,new),(lang,src,reverse(new))]:
                        assert structurally_valid(AlignResponse.model_validate(p),pair_request(ed,(s,t)))
                        idx,_,_,old,txt=next(row for row in rows if row[1:3]==(s,t))
                        assert old==(a if s==src else reverse(a))
                        view=saved_reader_alignment(p,s,t)
                        assert view['align']==saved_reader_alignment(old,s,t)['align']
                        assert structurally_valid(AlignResponse.model_validate(view),pair_request(ed,(s,t)))
                        pending.append((idx,old,p,txt))
                    record['pairs'][lang]=dict(before=digest(a),before_reverse=digest(reverse(a)),after=digest(new),source_text=digest('\n\n'.join(texts[src])),target_text=digest('\n\n'.join(texts[lang])),payload=new)
                else:
                    # Rehearse real directional rows and read them back. Roll back the supplement below.
                    for idx,old,p,txt in pending:
                        returned=db.execute('update page_translations set alignment_data=%s where id=%s and alignment_data=%s returning alignment_data,translated_text',(Jsonb(p),idx,Jsonb(old))).fetchone()
                        assert returned==(p,txt)
                    stream.write(dump(record)+'\n')
        db.rollback()
    archive.with_suffix('.tmp').replace(archive)
    (out/'decisions.json').write_text(dump(decisions))
    print(Counter(e['decision'] for e in decisions))
if __name__=='__main__':main()
