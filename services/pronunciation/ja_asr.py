import json
import sys
import time
from itertools import groupby
from pathlib import Path

import soundfile as sf
import torch
import torchaudio
from transformers import Wav2Vec2ForCTC

torch.set_num_threads(2)
device = "cpu"
name = sys.argv[1]
if name not in ("asr", "second"):
    raise ValueError(name)
v = {
    n: k
    for k, n in json.loads(
        Path("outputs/ja-pilot/" + name + "/vocab.json").read_text()
    ).items()
}
m = (
    Wav2Vec2ForCTC.from_pretrained("outputs/ja-pilot/" + name, local_files_only=True)
    .eval()
    .to(device)
)
print("loaded", name)


@torch.inference_mode()
def score(p):
    x, s = sf.read(p, dtype="float32")
    y = torchaudio.functional.resample(torch.from_numpy(x), s, 16000)
    if len(y) < 1000:
        return ""
    y = (y - y.mean()) / (y.var(unbiased=False) + 1e-7).sqrt()
    z = m(y[None].to(device)).logits[0].cpu()
    pred = "".join(
        v.get(k, "")
        for k, _ in groupby(z.argmax(-1).tolist())
        if k != m.config.pad_token_id
    )
    return pred


from ja_stage import out

if "--cuda" in sys.argv:
    out = out.with_name("ja-cuda")
import hashlib

if "--folder" in sys.argv:
    out = Path(sys.argv[sys.argv.index("--folder") + 1])

dst = out / (name + ".json")
scores = json.loads(dst.read_text()) if dst.exists() else {}
journal = dst.with_suffix(".jsonl")
if journal.exists():
    for line in journal.open():
        key, entry = json.loads(line)
        scores[key] = entry
while True:
    paths = list(out.glob("jaJP*.wav")) + sorted((out / "audio").glob("*.wav"))
    if "--masters" in sys.argv:
        store = Path(sys.argv[sys.argv.index("--masters") + 1])
        paths = [
            store / k[:2] / k[2:4] / (k + ".flac")
            for k in json.loads((out / "flacs.json").read_text())
        ]
    for p in paths:
        if ".tmp." in p.name or p.stem in scores:
            continue
        start = time.monotonic()
        s = score(p)
        scores[p.stem] = {
            "heard": s,
            "seconds": time.monotonic() - start,
            "sha": hashlib.sha256(p.read_bytes()).hexdigest(),
        }
        with journal.open("a") as f:
            f.write(json.dumps([p.stem, scores[p.stem]], ensure_ascii=False) + "\n")
        if len(scores) % 20 == 0 or len(scores) < 3:
            print(len(scores), s, flush=True)
    dst.with_suffix(".tmp").write_text(json.dumps(scores, ensure_ascii=False))
    dst.with_suffix(".tmp").replace(dst)
    if "--follow" not in sys.argv or (out / "finished").exists():
        break
    time.sleep(3)
