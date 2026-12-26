import json, os, time, subprocess,sys,hashlib
from pathlib import Path
import soundfile as sf
import concurrent.futures
os.chdir(Path.home()/'work/batch345')
items=json.loads(Path('items.json').read_bytes())
base=Path.home()/'Documents/MFA/pretrained_models'
env=Path(sys.prefix)
assert list((env/'conda-meta').glob('montreal-forced-aligner-3.4.5-*.json'))
os.environ.update(PATH=str(env/'bin')+':'+os.environ['PATH'],OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
def convert(h):
 v,text=items[h]
 path=Path(h+'.flac')
 while not path.exists():time.sleep(.3)
 for i in range(60):
  if hashlib.sha256(path.read_bytes()).hexdigest()==h:break
  time.sleep(.2)
 else:raise ValueError(h)
 x,s=sf.read(path)
 sf.write(h+'.wav',x,s,subtype='PCM_24')
 Path(h+'.lab').write_text(text)
 return len(x)/s
def run(size):
 n=int(size.split('-')[0])
 d=Path(size)
 d.mkdir(exist_ok=True)
 if (d/'report.json').exists():return
 for h in list(items)[:n]:
  folder=d/'corpus'/items[h][0]
  folder.mkdir(exist_ok=True,parents=True)
  for ext in ['.wav','.lab']:
   dest=folder/(h+ext)
   if not dest.exists():os.link(h+ext,dest)
 cmd=['mfa','align','corpus',base/'dictionary/german_mfa.dict',base/'acoustic/german_mfa.zip','aligned','--output_format','json','-j','2','--g2p_model_path',base/'g2p/german_mfa.zip']
 start=time.monotonic()
 with (d/'run.log').open('w') as f:
  subprocess.run(cmd,env=dict(os.environ,MFA_ROOT_DIR=str(d.resolve()/'tmp')),cwd=d,stdout=f,stderr=subprocess.STDOUT,check=True)
 elapsed=time.monotonic()-start
 results={}
 for f in (d/'aligned').glob('**/*.json'):
  obj=json.loads(f.read_bytes())
  if 'tiers' in obj:results[f.stem]=[[round(a,3),round(b,3),w] for a,b,w in obj['tiers']['words']['entries'] if w.strip()]
 report=dict(size=n,elapsed=elapsed,audio=sum(durations[:n]),returned=len(results))
 print(report,flush=True)
 (d/'words.json').write_text(json.dumps(results))
 (d/'report.json').write_text(json.dumps(report))
with concurrent.futures.ThreadPoolExecutor(6) as pool:
 durations=list(pool.map(convert,items))
with concurrent.futures.ThreadPoolExecutor(3) as pool:
 list(pool.map(run,['4800','2400','600','1200','150','600-repeat']))
