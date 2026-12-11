"""Size a catalog migration against released source slots, using the production request builder."""
import argparse
import json
from itertools import accumulate
from pathlib import Path

from api.services.translation_pipeline import build_translation_request

out = Path(__file__).resolve().parent
root = Path("work/catalog-parser-backfill-v2/production-staging")
parser = argparse.ArgumentParser()
parser.add_argument("lang")
args = parser.parse_args()
changes = []
checked = 0

def compact(text):
    return "".join(text.split())

def cuts(sentences):
    return list(accumulate(len(compact(s)) for s in sentences))[:-1]

for book in json.loads((root / "release-selection.json").read_text()):
    if book["source"] != args.lang:
        continue
    bundle = Path(book["bundle"])
    for lp in json.loads((bundle / "layout.json").read_text())["pages"]:
        blocks = [b["text"] for b in lp["blocks"] if b["type"] == "text" and b["text"].strip()]
        raw = "\n\n".join(blocks)
        flat = compact(raw)
        positions = [i for i,c in enumerate(raw) if not c.isspace()]
        cursor = 0
        for page in lp["catalog_pages"]:
            checked += 1
            prev = json.loads((bundle/"pages"/f"{page:05}"/f"{args.lang}.json").read_text())
            findings = []
            for par in prev["paragraphs"]:
                old_text = [s["target"] for s in par["sentences"]]
                line = "".join(map(compact,old_text))
                start = flat.index(line,cursor)
                cursor = start + len(line)
                source = raw[positions[start]:positions[cursor-1]+1]
                assert "\n\n" not in source
                # Use the production segmenter, including numeric citation handling.
                req, = build_translation_request(source,args.lang).paragraphs
                new_text = [s.source for s in req.sentences]
                assert "".join(map(compact,new_text)) == line
                old, new = set(cuts(old_text)), set(cuts(new_text))
                if old != new:
                    findings.append(dict(par=par["par_id"],removed=sorted(old-new),added=sorted(new-old)))
            if findings:
                changes.append(dict(book=book["id"],page=page,targets=book["targets"],changes=findings))
(out/f"{args.lang}.json").write_text(json.dumps(dict(pages_checked=checked,changed_pages=changes),ensure_ascii=False))
