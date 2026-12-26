"""Offline source screen. Input contains only master digests and language codes."""

import hashlib
import json
import os
from pathlib import Path

import soundfile as sf
import torch
import whisper
from scipy.signal import resample_poly

os.umask(0o077)


def verify(path, h):
    if hashlib.sha256(path.read_bytes()).hexdigest() != h:
        raise ValueError(path)


verify(
    Path("small.pt"), "9ecf779972d90ba49c06d968637d720dd632c55bbf19d441fb42bf17a411e794"
)
model = whisper.load_model("small.pt", device="cuda")
dest = Path("asr.jsonl")
done = {r["h"] for r in map(json.loads, dest.open())} if dest.exists() else set()
with dest.open("a") as f:
    for lang in ["it", "fr", "de", "es", "en"]:
        items = []
        for r in map(json.loads, Path("blind.jsonl").read_text().splitlines()):
            if r["lang"] != lang or r["h"] in done:
                continue
            path = Path("masters") / (r["h"] + ".flac")
            verify(path, r["h"])
            items.append((sf.info(path).duration, r["h"], path))
        items.sort()
        for start in range(0, len(items), 20):
            batch = items[start : start + 20]
            mels = []
            for duration, h, path in batch:
                x, sr = sf.read(path, dtype="float32")
                assert sr == 24000
                x = resample_poly(x, 2, 3)
                mels.append(whisper.log_mel_spectrogram(whisper.pad_or_trim(x)))
            results = whisper.decode(
                model,
                torch.stack(mels).cuda(),
                whisper.DecodingOptions(
                    language=lang, without_timestamps=True, fp16=True
                ),
            )
            for (duration, h, path), res in zip(batch, results, strict=True):
                text = (
                    res.text
                    if duration <= 30
                    else model.transcribe(
                        resample_poly(sf.read(path, dtype="float32")[0], 2, 3),
                        language=lang,
                        temperature=0,
                    )["text"]
                )
                print(
                    json.dumps(
                        {"h": h, "lang": lang, "text": text, "seconds": duration}
                    ),
                    file=f,
                    flush=True,
                )
            print(lang, start + len(batch), len(items))
