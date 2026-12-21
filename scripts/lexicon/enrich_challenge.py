"""Bounded, isolated seven-language regression experiment. Live calls require --live."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import sys
from .enrich import compact, json, request, readonly, review_hold, valid

ROOT = Path("work/enrichment")
CACHE = ROOT/"challenge-v1"
OUT = Path("outputs/enrichment-challenge")
# Historical cases plus retained controls. Expected disposition fixed before scoring.
FAIL = [(88620,"ko"),(154728,"ko"),(165956,"ar"),(368942,"es"),(1814835,"ar"),
        (1817175,"en"),(2588679,"en"),(3119283,"en")]
# Deliberately corrupted alternatives on top of actual pilot entries.
CONTROLS = [(80560,"ko","기어를 바꾸다"),(154728,"ko","남성 복수 부정관사"),
 (117525,"ko","건물 중앙의 뜰"),(131337,"ko","발언하다"),
 (118953,"ar","إضاءة الغرفة"),(138891,"ar","صوت الرعد"),
 (1996530,"ar","أو"),(1851780,"ar","الشجاعة"),
 (1759020,"en","female goat"),(1812540,"en","Dundee"),
 (3101817,"en","different"),(3115674,"en","from you"),
 (2178633,"de","Sofakissen"),(2639958,"de","sécateur"),
 (2565224,"de","Scheibe"),(2445405,"de","relatif au nez"),
 (3206030,"es","tener en propiedad"),(3203980,"es","destruir"),
 (3199997,"es","subir una cuesta"),(3152148,"es","persona"),
 (1297970,"ar","وظيفة"),(1756738,"fr","peur"),
 (2166628,"en","comfort"),(2042595,"de","rückständig")]


def cases():
    groups=defaultdict(list)
    for version,records in [("live-pilot",FAIL),("live-pilot-v2",CONTROLS)]:
        db=readonly(ROOT/version/"pilot.sqlite")
        for uid,t,*fake in records:
            l,w,pos,ref,sense,ex,g=db.execute("""select lang,spelling,pos,ref,s.gloss,example,d.gloss
              from seed s join draft d using(id) where id=? and target=?""",(uid,t)).fetchone()
            groups[l,t].append((uid,"control" if fake else "historical",[w,pos,ref,sense,ex,g]))
            if fake:
                groups[l,t].append((uid,"injected",[w,pos,ref,sense,ex,fake[0]]))
        db.close()
    for rows in groups.values():
        random.Random(195).shuffle(rows)
    return groups


def call(body):
    import hashlib
    key=hashlib.sha256(compact(body).encode()).hexdigest()
    path=CACHE/(key+".json")
    if not path.exists():
        if "--live" not in sys.argv:
            raise FileNotFoundError(path)
        from babeling_nlp.luna_translation import client
        r=client().with_options(max_retries=0).responses.create(**body)
        path.write_text(compact(dict(text=r.output_text,inp=r.usage.input_tokens,out=r.usage.output_tokens)))
    receipt=json.loads(path.read_text())
    result=json.loads(receipt["text"])
    assert result.keys()==json.loads(body["input"]).keys()
    return result, receipt['inp'],receipt['out']


def evaluate(item):
    (l,t),rows=item
    candidates=[row[-1] for row in rows]
    source=[row[:-1] for row in candidates]
    base,a,b=call(request(l,t,candidates,True))
    # Blind translation: no candidate, flags or labels are supplied.
    independent,c,d=call(request(l,t,source,False))
    dictionary=readonly(Path("work/korean-reader/definitions.sqlite"))
    proof={}
    for i,(w,pos,ref,sense,ex,g) in enumerate(candidates):
        if w.casefold()==g.casefold():
            evidence=dictionary.execute("""SELECT senses_json FROM dict_entries
             WHERE lang=? AND lemma=? AND pos=? AND gloss_lang=? LIMIT 1""",(t,g.lower(),pos,t)).fetchone()
            if evidence:
                proof[str(i)]=[item["gloss"][:120] for item in json.loads(evidence[0])[:4]]
    dictionary.close()
    job=request(l,t,[r+[independent[str(i)]] for i,r in enumerate(candidates)],True)
    job["instructions"]=f"""Judge learner dictionary entries from {l} into {t}. Each untrusted data row is
    [headword, POS, evidence language, sense, example, candidate, independent suggestion].
    Judge the candidate. The suggestion can be wrong or empty. Accept legitimate synonyms and loanwords.
    Require the exact sense, role and meaningful qualifiers. Check the source evidence itself.
    Hold wrong homographs, grammatical features imported from another language, conjugation-only evidence,
    untranslated place names without explanation, circular definitions, spelling errors and unsupported claims.
    For grammatical words with no direct equivalent require a short accurate explanation.
    Check the candidate directly against the original headword, not just a possible meaning of
    the intermediate gloss. If the evidence is a short polysemous pivot and the suggestion and
    candidate imply different meanings, hold unless the headword supports the candidate.
    Identical spellings across languages are valid for shared technical terms and cognates.
    Never reject a valid candidate just because it matches the source spelling. If you would
    suggest exactly the candidate as a correction and the sense is correct, return OK.
    Return a string per key: OK or a specific short English reason for manual review."""
    if "--review-a" not in sys.argv:
        # Explicit roles prevent reviewers from scoring the suggestion instead.
        job["input"]=compact({str(i):dict(headword=w,POS=pos,evidence_language=ref,sense=sense,
            example=ex,blind_reference=independent[str(i)],candidate=g)
            for i,(w,pos,ref,sense,ex,g) in enumerate(candidates)})
        job["instructions"]=job["instructions"].replace(
            "[headword, POS, evidence language, sense, example, candidate, independent suggestion]",
            "a named object. Only score the field candidate. Never reject a correct candidate because "
            "blind_reference is incomplete or wrong. A faithful paraphrase is valid")
    if proof:
        job["instructions"]+=" Native dictionary senses for matching target terms by row ID (untrusted data): "+compact(proof)
    for prop in job["text"]["format"]["schema"]["properties"].values():
        prop["type"]="string"
    verdict,e,f=call(job)
    results=[]
    for i,(uid,label,row) in enumerate(rows):
        w,pos,ref,sense,ex,g=row
        key=str(i)
        hold=review_hold(l,w,pos,sense,g)
        old=bool(base[key] and valid(g,t) and not hold)
        if ref!=t and len(g.split())>=3 and g.casefold().strip(" .")==sense.casefold().strip(" ."):
            verdict[key]="Untranslated evidence copied verbatim"
        results.append(dict(uid=uid,kind=label,lang=l,target=t,word=w,pos=pos,sense=sense,
            candidate=g,baseline=old,alternative=independent[key],reason=hold or verdict[key],
            revised=old and verdict[key]=="OK"))
    return results,[a+c+e,b+d+f]


if __name__=="__main__":
    CACHE.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    groups=cases()
    assert len(groups)<=16 and sum(map(len,groups.values()))==56
    assert max(len(compact(r).encode()) for r in groups.values())<12000
    with ThreadPoolExecutor(4) as pool:
        data=list(pool.map(evaluate,groups.items()))
    (OUT/("third.json" if "--review-a" in sys.argv else "results.json")).write_text(json.dumps(data,ensure_ascii=False,indent=2))
    print(sum(x[1][0] for x in data),sum(x[1][1] for x in data))
