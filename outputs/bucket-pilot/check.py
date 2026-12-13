"""Offline serialization test using a historical candidate, not a production export."""
from pathlib import Path
import gzip, json, hashlib

out = Path(__file__).resolve().parent
source = out.parent / "catalog-sentence-migration/candidate/candide.jsonl.gz"

def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

def reverse(p):
    a = p["align"]
    return {**p, "src": p["tgt"], "tgt": p["src"],
            "align": {"srcToTgt": a["tgtToSrc"], "tgtToSrc": a["srcToTgt"]}}

sizes = []
with gzip.open(source) as pages:
    for line in pages:
        page = json.loads(line)
        data = {k: page[k] for k in ("book", "reader_page", "source", "editions")}
        data["pairs"] = {k: v["payload"] for k,v in page["pairs"].items()}
        blob = gzip.compress(encode(data), compresslevel=6, mtime=0)
        restored = json.loads(gzip.decompress(blob))
        assert restored == data
        for lang,p in restored["pairs"].items():
            assert hashlib.sha256(encode(p)).hexdigest() == page["pairs"][lang]["after_sha256"]
            assert reverse(reverse(p)) == p
        if not sizes:
            (out / "sample-page.json.gz").write_bytes(blob)
        sizes.append(len(blob))
print(len(sizes),sum(sizes),max(sizes))
