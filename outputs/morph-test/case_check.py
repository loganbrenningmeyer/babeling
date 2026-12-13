"""Check a strict spelling index against a normalized index for French."""
from pathlib import Path
from collections import defaultdict
exact=defaultdict(set)
fold=defaultdict(set)
for line in Path('work/dict-options/fr.csv').open():
 fields=line.rstrip().split(';')
 if len(fields)<10:continue
 if fields[0]:lemma=fields[0]
 form=fields[9]
 if form.lower() in ('et','en','ai','suis',"n'","n’"):
  exact[form].add(lemma)
  fold[form.lower()].add(lemma.lower())
for w in sorted(fold):print(w,sorted(fold[w]),sorted(exact[w]))
assert 't' in fold['et'] and 'T' not in exact['et'] and 'et' in exact['et']
assert 'avoir' in exact['ai'] and {'suivre','être'}<=exact['suis']
