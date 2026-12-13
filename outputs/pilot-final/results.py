from review import *
cases=json.load(open('cases.json'))
results={int(i):z for f in glob.glob('assisted/*.json') for i,z in json.load(open(f)).items() if int(i)<4000}
reported={i:z for i,z in sorted(results.items()) if z.strip().upper().strip('.')!='OK'}
def key(i):return flags[i][:3] if i<len(flags) else open('repeat.tsv').readlines()[i-len(flags)].split('\t')[:3]
if __name__=='__main__':
 print(len(results),len(reported),Counter(cases[str(i)][1] for i in reported))
 for i,z in list(reported.items())[:9]:print(i,*key(i),z[:115])
