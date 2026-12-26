"""Offline catalog sample and isolated, bounded Spanish paired trial."""
import base64, fcntl, json, os, random, secrets, sqlite3, threading, time, urllib.request
from types import SimpleNamespace
from controller import serve, schedule, drain, spent, open_groups
from fleet import Fleet, save, digest
from prepare import default, schema

folder = default/'spanish/test'
voice='esESm12-v1'
src=default/'queue.db'


def prepare():
    source=sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)
    assert source.execute("select value from meta where key='image'").fetchone()[0]==os.environ['BABELING_TTS_IMAGE']
    assert spent(source)+.20<25
    if (folder/'queue.db').exists():return
    rng=random.Random(1543)
    db=sqlite3.connect(folder/'building.db')
    schema(db)
    db.execute("create table sample(id integer primary key,original integer,cohort text,book text)")
    db.execute("create table observed(job integer,attempt integer,worker text,session text,seed integer,ref text,seconds real,bad integer,sha text)")
    chosen=[]
    for state,lo,hi,n in [('quarantine',1,10,10),('quarantine',11,20,14),('quarantine',21,35,16),('quarantine',36,50,14),('quarantine',51,65,10),('accepted',1,65,16),('held',66,99,8),('held',100,149,8),('held',150,199,8),('held',200,260,8)]:
        rows=source.execute("""select j.id,text,j.size,(select min(book) from titles t where t.unit=u.id)
            from jobs j join units u on u.id=j.unit where j.voice=? and j.kind='passage'
            and state=? and size between ? and ? order by j.id""",(voice,state,lo,hi)).fetchall()
        for jid,t,size,b in rng.sample(rows,n):chosen.append((size,jid,t,state,b))
    for i,(size,jid,t,state,b) in enumerate(sorted(chosen)):
        db.execute("insert into units values(?,'es','passage',?)",(i,t))
        db.execute("insert into sample values(?,?,?,?)",(i,jid,state,b))
        for arm in ('short','full'):
            db.execute("insert into jobs(id,unit,voice,kind,size) values(?,?,?,'passage',?)",(2*i+int(arm=='full')+1,i,arm,size))
    db.commit()
    db.close()
    (folder/'building.db').replace(folder/'queue.db')


class Trial(Fleet):
    def __init__(self):
        super().__init__(folder,folder,1)
        self.source['refs']={k:self.source['refs'][k] for k in (voice,voice+'w')}
        self.tests={'check':dict(id='check',kind='passage',items=[[voice,'test',voice+'w','Era una tarde de verano.']])}

    def probe(self,r,event):
        assert event['keys']==[[voice,'test']]
        self.db.execute("update workers set stage='active',passrate=1,wordrate=1 where id=?",(r['id'],))
        self.last_probe[r['id']]=time.monotonic()

    def lease(self,r):
        db=self.db
        old=db.execute('select batch from leases where worker=? and session=? and expires>?',(r['id'],r['session'],time.time())).fetchone()
        if old:return json.loads(old[0])
        row=db.execute("""select unit/16,voice,attempt from jobs where state='pending'
            order by attempt,unit/16,case when unit/16%2=0 then voice='full' else voice='short' end,unit limit 1""").fetchone()
        if not row:return {'wait':3}
        group,arm,attempt=row
        key=secrets.token_hex(16)
        ref=voice+('w' if arm=='short' else '')
        items=[]
        for jid,t in db.execute("""select j.id,u.text from jobs j join units u on j.unit=u.id
          where state='pending' and j.unit/16=? and voice=? and attempt=? order by j.unit limit ?""",(group,arm,attempt,1 if attempt else 16)).fetchall():
            items.append([arm,str(jid),ref,t])
            db.execute("update jobs set state='leased',lease=? where id=?",(key,jid))
        job=dict(id=key,kind='passage',items=items,seed=14135+group+1000003*attempt,split=attempt==2)
        db.execute('insert into leases values(?,?,?,?,?,null)',(key,r['id'],r['session'],time.time()+720,json.dumps(job)))
        print('Batch',group,arm,attempt,len(items))
        return job

    def receive(self,job,metrics,clips):
        for arm,jid,data in clips:
            x=self.db.execute("select j.attempt,l.worker,l.session from jobs j join leases l on l.id=j.lease where j.id=? and l.id=?",(jid,job['id'])).fetchone()
            if not x:continue
            raw=base64.b64decode(data,validate=True)
            sha=digest(raw)
            save(folder/'raw'/(sha+'.wav'),raw)
            i=metrics['keys'].index([arm,jid])
            self.db.execute("insert into observed values(?,?,?,?,?,?,?,?,?)",(jid,*x,job['seed'],job['items'][i][2],metrics['durations'][i],metrics['bad'][i],sha))
        super().receive(job,metrics,clips)

    def retry(self,jid,reason):
        super().retry(jid,reason)
        self.db.execute("update jobs set state='quarantine' where id=? and voice='full'",(jid,))


if __name__=='__main__':
    guard=(folder/'lock').open('a')
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    prepare()
    f=Trial()
    assert not open_groups(f.db)
    args=SimpleNamespace(folder=folder,url=os.environ['BABELING_TTS_URL'],priority='low',slots=1,candidates=1,life=3200,budget=.20,max_launches=3)
    lock=threading.RLock()
    server=serve(f,57864,lock)
    try:
        token=secrets.token_hex(24)
        f.db.execute("delete from workers where id='verify'")
        f.register('verify',token)
        req=urllib.request.Request(args.url+'/event',b'{"event":"start"}',headers={'Authorization':'Bearer '+token,'X-Worker':'verify','X-Session':'probe'})
        with urllib.request.urlopen(req,timeout=20) as r:r.read()
        assert f.db.execute("select 1 from workers where id='verify' and session='probe'").fetchone()
        with f.db:f.db.execute("delete from workers where id='verify'")
        schedule(f,args,lock)
    finally:
        server.shutdown()
        server.server_close()
        drain(f.db)
        print('closed',spent(f.db))
