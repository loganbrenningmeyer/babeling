from results import *
verdict={int(Path(f).stem):json.load(open(f)) for f in glob.glob('confirm/*.json')}
issues={i:v for i,v in sorted(verdict.items()) if v['decision']!='keep'}
if __name__=='__main__':
 print(len(results),len(reported),len(verdict),Counter(v['decision'] for v in issues.values()))
 for i,v in issues.items():print(i,*key(i),v['decision'],v['why'][:60])
