"""Compare complete boundary sets against the intended reader sentences."""
import csv
from evaluate import LANGS, OUT, compact, cuts, icu_parts
from binaryalign.tokenization.segmenter import Segmenter

with (OUT / "fixture-results.tsv").open("w") as out:
    writer = csv.writer(out, delimiter="\t")
    writer.writerow(["lang","case","system","exact","missing","extra","output"])
    rows = list(csv.reader((OUT / "fixtures.tsv").open(), delimiter="\t"))
    for lang in LANGS:
        model = Segmenter(lang)
        for code, label, marked in rows:
            if code != lang:
                continue
            parts = marked.split("|")
            text = " ".join(parts)
            expected = cuts(parts)
            base = model.split_sents(text)
            joined = []
            for part in base:
                if joined and joined[-1].endswith(";"):
                    joined[-1] += " " + part
                else:
                    joined.append(part)
            for name, spans in [("current",base),("semicolon",joined),("icu",list(icu_parts(text,lang)))]:
                assert compact("".join(spans)) == compact(text)
                predicted = cuts(spans)
                writer.writerow([lang,label,name,int(predicted == expected),len(expected-predicted),
                                 len(predicted-expected)," | ".join(s.strip() for s in spans)])
