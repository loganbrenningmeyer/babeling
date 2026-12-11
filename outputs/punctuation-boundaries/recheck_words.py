"""Run from the repo root in the Babeling environment with packages/binaryalign/src on PYTHONPATH."""
import csv
from collections import Counter
from itertools import accumulate
from audit import OUT, RELEASE, compact, json, Path
from binaryalign.tokenization.segmenter import Segmenter

engines = {}
books = {b["id"]: Path(b["bundle"]) for b in json.loads(RELEASE.read_text())}
counts = Counter()
with (OUT/"candidates.tsv").open() as src, (OUT/"word-checks.tsv").open("w") as dst:
    reader = csv.DictReader(src, delimiter="\t")
    writer = csv.DictWriter(dst, [*reader.fieldnames,"current_split"], delimiter="\t")
    writer.writeheader()
    for r in reader:
        if r["mark"] not in {"hyphen","apostrophe or quote"} or r["detail"] != "between touching letters":
            continue
        root = books[r["book"]]
        page, pid, sid = (int(r[k]) for k in ("page","paragraph","left_id"))
        lang = r["lang"]
        page_doc = json.loads((root/"pages"/f"{page:05}"/(lang+".json")).read_text())
        par = next(p for p in page_doc["paragraphs"] if p["par_id"] == pid)
        slots = par["sentences"]
        flat = compact("".join(s["target"] for s in slots))
        offset = sum(len(compact(s["target"])) for s in slots if s["sent_id"] <= sid)
        layout = json.loads((root/"layout.json").read_text())
        matches = [b["text"] for lp in layout["pages"] if page in lp["catalog_pages"]
                   for b in lp["blocks"] if compact(b.get("text") or "") == flat]
        assert matches and len(set(matches)) == 1
        if lang not in engines:
            engines[lang] = Segmenter(lang)
        parts = engines[lang].split_sents(matches[0])
        assert compact("".join(parts)) == flat
        exists = offset in list(accumulate(len(compact(s)) for s in parts))[:-1]
        writer.writerow(dict(r,current_split=exists))
        counts[r['mark'],exists] += 1
print(counts)
