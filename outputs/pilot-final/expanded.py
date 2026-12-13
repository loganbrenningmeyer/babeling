from assist import *
extras=json.load(open('extra.json'))
cases.clear()
for i,(b,n,k,_,rows) in enumerate(extras):
 cases[4000+i]=[k,'repetition or shifted clause',[row[1:] for row in rows]]
with ThreadPoolExecutor(10) as pool:list(pool.map(run,group()))
