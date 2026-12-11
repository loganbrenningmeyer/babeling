"""Compare the same intended boundaries before and after repair."""
import csv
from itertools import accumulate
from pathlib import Path

from binaryalign.tokenization.segmenter import Segmenter

out = Path(__file__).resolve().parent
cases = list(csv.reader((out.parent / "sentence-split-evaluation/fixtures.tsv").open(), delimiter="\t"))
models = {}
rows = []
for lang, label, marked in cases:
    if lang not in models:
        models[lang] = Segmenter(lang)
    model = models[lang]
    text = marked.replace("|", " ")
    reference = {i for i, c in enumerate(marked) if c == "|"}
    old = {s.start_char for s in list(model.nlp(text).sents)[1:]
           if not (text[s.start_char-1].isalpha() and text[s.start_char:s.start_char+1] == "-"
                   and text[s.start_char+1:s.start_char+2].isalpha())}
    after = model.split_sents(text)
    assert " ".join(after) == text or "".join("".join(after).split()) == "".join(text.split())
    def starts(parts):
        cursor = 0
        indices = []
        for part in parts:
            start = text.index(part, cursor)
            indices.append(start)
            cursor = start + len(part)
        return set(indices[1:])
    expected = {i + 1 for i in reference}
    for name, boundaries in [('Previous',old), ('Repaired',starts(after))]:
        rows.append([lang,label,name,int(expected == boundaries),len(boundaries-expected),len(expected-boundaries)])
with (out / 'paired-cases.tsv').open('w') as fp:
    writer = csv.writer(fp, delimiter='\t')
    writer.writerow(['language','case','splitter','exact','extra','missed'])
    writer.writerows(rows)
