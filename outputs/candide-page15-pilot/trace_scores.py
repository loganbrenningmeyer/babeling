"""Replay the four disputed word rows with the local pilot checkpoint."""
import json
from pathlib import Path

from babeling_nlp.align import Aligner
from repair_catalog import CHECKPOINT

out = Path(__file__).resolve().parent
old_dir = Path("work/catalog-parser-backfill-v2/bundles/candide/pages/00015")
backbone = next(Path.home().glob(".cache/huggingface/hub/models--microsoft--mdeberta-v3-base/snapshots/*/spm.model")).parent
aligner = Aligner(str(backbone), str(CHECKPOINT))
impl = aligner.binaryalign
sources = ["enfants", "sanglantes", "besoins", "naturels"]
report = {"threshold": aligner.reader_threshold, "languages": {}}

for lang, targets in [("en", ["children", "bloody", "needs", "natural"]),
                      ("de", ["Kinder", "blutigen", "Bedürfnissen", "natürlichen"])]:
    runs = {}
    for label, directory in [("original", old_dir), ("merged", out)]:
        doc = json.loads((directory / f"fr-{lang}.json").read_text())
        rows = []
        for sid in sorted({doc["src"]["sentIds"][doc["src"]["words"].index(w)] for w in sources}):
            indices = [doc[side]["sentToWordIds"][str(sid)] for side in ("src", "tgt")]
            s, t = [[doc[side]["words"][i] for i in ids] for side, ids in zip(("src","tgt"),indices)]
            enc = impl.tokenizer.encode_batch([s], [t])
            for k, words in enumerate((s, t)):
                for i, w in enumerate(words):
                    if w in sources + targets:
                        pieces = [p for p, wid, seq in zip(enc.tokens(), enc.word_ids(), enc.sequence_ids()) if seq == k and wid == i]
                        assert "".join(pieces).replace("▁","") == w, (w,pieces)
            size = int(enc.attention_mask.sum())
            assert size < impl.tokenizer.max_length
            f, r = impl._student_grids([(s,t), (t,s)])
            for i,w in enumerate(s):
                if w not in sources:
                    continue
                kept = doc["align"]["srcToTgt"].get(str(indices[0][i]),[])
                for j,v in enumerate(t):
                    if v in targets:
                        rows.append(dict(source=w,target=v,forward=float(f[i,j]),reverse=float(r[j,i]),saved=indices[1][j] in kept,subwords=size))
        runs[label] = rows
    report["languages"][lang] = runs
(out/"score-trace.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
