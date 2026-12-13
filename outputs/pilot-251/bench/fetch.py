import json,os,subprocess,random,time,gzip
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from api.services.catalog_storage import _client
from api.services.catalog_bucket import PublicRelease
root=Path('work/bucket-full/verified/reader')
d=json.loads(subprocess.check_output(['railway','variables','-s','babeling','--json']))
assert d['AWS_ENDPOINT_URL']=='https://t3.storageapi.dev' and d['RAILWAY_ENVIRONMENT_NAME']=='production'
os.environ.update({k:v for k,v in d.items() if k.startswith('AWS_')})
client=_client()
def fetch(path):
 b=path.parent.name
 for trial in range(3):
    try:
        rel=PublicRelease(client,d['AWS_S3_BUCKET_NAME'],dict(key=f'copies/2026-12-12-01/reader/{b}/manifest.json',sha256=path.read_text().strip()),b)
        nums=list(rel.manifest['pages'])
        random.Random(b+'251').shuffle(nums)
        for n in nums:
            t=time.perf_counter();blob=rel._page_blob(int(n));ms=1000*(time.perf_counter()-t)
            data=json.loads(gzip.decompress(blob))
            if not any(data['alignments'].values()):continue
            Path(__file__).with_name(b+'.gz').write_bytes(blob)
            print(b,n,round(ms),len(blob),trial,flush=True)
            return
        raise ValueError('empty')
    except Exception as e:
        if trial==2:raise
with ThreadPoolExecutor(6) as pool:list(pool.map(fetch,sorted(root.glob('*/manifest.json'))))
