"""Replay an already aligned page in disposable caches, without starting MFA."""
import process_selection as p
import json,sqlite3,tempfile,time
from pathlib import Path
def main():
    p.review.prepare()
    root=p.OUT
    p.texts={}
    for c,j,h,t,v,attempt in p.query(f"""select json_build_array(campaign,s.source_job,encode(s.master_sha,'hex'),requested_text,voice,attempt)
      from audio_source s join audio_take using(lookup_sha,master_sha) where kind!='word' and encode(edition_sha,'hex')='{p.RUN}'"""):
        ref=(c,j,h)
        p.texts[ref]=t
        p.voices[ref]=v
        if attempt>=2:p.retries.add(ref)
    rows=[]
    for path in sorted((root/p.review.batch).glob('*.json'))[:3]:
        rows.extend(p.review.page_data(p.review.pages.index(json.loads(path.read_bytes())['page']))[0])
    assert rows
    with tempfile.TemporaryDirectory() as tmp:
        p.OUT=Path(tmp)
        import shutil
        shutil.copy(root/'mfa345.db',p.OUT/'mfa345.db')
        p.provider=p.mfa_provider.Provider(p.OUT,p.review.stores)
        p.recipe='test'
        p.db=sqlite3.connect(':memory:')
        p.db.execute('create table clip(id text primary key,body text)')
        for mode in ['baseline','fast','warm']:
            if mode=='fast':
                p.db.execute('delete from clip')
                p.build.FAST_AAC=True
                p.word_pool=p.ProcessPoolExecutor(4,mp_context=p.multiprocessing.get_context('spawn'),initializer=p.init_words,initargs=(p.review.stores,p.OUT))
            start=time.monotonic()
            p.schedule_words(rows)
            results=[p.paragraph(r) for r in rows]
            elapsed=time.monotonic()-start
            clips=[c for r in results for item in r for c in item.get('clips',[])]
            print(mode,elapsed,len(clips),len(set(c['sha'] for c in clips)))
            assert clips
            for c in clips:c.pop('sha')
            if mode=='baseline':baseline=results
            else:assert results==baseline
        p.word_pool.shutdown()
if __name__=='__main__':main()
