"""Local, opt-in passage screening and shadow retakes. No queue writes."""

import argparse
import csv
import hashlib
import json
import os
import sys
from pathlib import Path


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temp.replace(path)


def transcribe(files, out):
    import scipy.signal
    import soundfile as sf
    import torch
    import whisper

    torch.set_num_threads(4)
    for model in ["small", "base"]:
        cache = out / ("asr.json" if model == "small" else "base.json")
        data = json.loads(cache.read_text()) if cache.exists() else {}
        # A full catalog can take many hours. Checkpoint only the new batch.
        journal = cache.with_suffix(".jsonl")
        if journal.exists():
            with journal.open("rb+") as log:
                while line := log.readline():
                    if not line.endswith(b"\n"):
                        log.truncate(log.tell() - len(line))
                        break
                    data.update(json.loads(line))
        todo = [h for h in files if h not in data]
        if not todo:
            save(cache, data)
            journal.unlink(missing_ok=True)
            continue
        engine = whisper.load_model(model, device="cpu")
        opts = whisper.DecodingOptions(
            language="ar", fp16=False, without_timestamps=True, sample_len=120
        )
        for offset in range(0, len(todo), 8):
            batch = todo[offset : offset + 8]
            mel = []
            for h in batch:
                x, s = sf.read(files[h], dtype="float32")
                if s != 24000 or x.ndim != 1 or len(x) > 30 * s:
                    raise ValueError("Expected mono 24 kHz, at most 30 seconds")
                audio = scipy.signal.resample_poly(x, 2, 3)
                mel.append(whisper.log_mel_spectrogram(whisper.pad_or_trim(audio)))
            with torch.inference_mode():
                decoded = engine.decode(torch.stack(mel), opts)
            for h, r in zip(batch, decoded, strict=True):
                data[h] = [r.text, r.avg_logprob, r.no_speech_prob]
            with journal.open("a") as log:
                print(json.dumps({h: data[h] for h in batch}), file=log)
            if offset % 80 == 0:
                print(model, offset + len(batch), "of", len(todo), flush=True)
        save(cache, data)
        journal.unlink(missing_ok=True)
        del engine


def render(plan, out):
    import soundfile as sf
    import torch

    from arabic_policy import VOICES
    from silma_worker import Renderer

    root = Path(__file__).resolve().parents[2] / "outputs"
    pilot = root / "silma-pilot"
    sys.path.insert(0, str(pilot / "source/src"))
    os.chdir(pilot)
    torch.set_num_threads(4)
    engine = None
    for row in plan:
        if row["action"] != "retry":
            continue
        if row["voice"] not in VOICES:
            raise ValueError("Unexpected voice")
        for j in (1, 2):
            p = out / filename(row, j)
            if p.exists():
                continue
            if engine is None:
                engine = Renderer(
                    "mps", (root / "arabic-female/refs/omar.wav").read_bytes()
                )
            text, kind, seed, attempt = recipe(row, j)
            audio = engine.render(
                [text],
                seed,
                row["voice"],
                kind,
                attempt,
            )[0]
            sf.write(
                p.with_suffix(".tmp"), audio, 24000, format="WAV", subtype="PCM_16"
            )
            p.with_suffix(".tmp").replace(p)


def recipe(row, j):
    text = row["text"]
    short = text.strip().strip('«»".،؟!؛: ')
    if (
        j == 1
        and row["reason"] == "extra final consonant"
        and short
        and len(short.split()) == 1
        and short != text
    ):
        return short, "word", 51221 + row["id"] + 3, 0
    return text, "passage", 30419 + row["id"] + j * 100003, j - 1


def filename(row, j):
    token = hashlib.sha256(
        json.dumps([row["sha"], row["voice"], row["text"], row["id"]]).encode()
    ).hexdigest()
    suffix = "-word" if recipe(row, j)[1] == "word" else ""
    return f"{token}-{j}{suffix}.wav"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage", choices=["decode", "plan", "render", "rescore", "select"]
    )
    parser.add_argument("audit", type=Path)
    args = parser.parse_args()
    audit = args.audit.resolve()
    out = audit / "semantic"
    out.mkdir(exist_ok=True)

    def read(name):
        return json.loads((out / name).read_text())

    with (audit / "results.csv").open() as f:
        records = list(csv.DictReader(f))
    files = {}
    for r in records:
        if r["kind"] != "passage" or r["state"] != "accepted":
            continue
        path = audit / r["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != r["sha"]:
            raise ValueError("Changed baseline")
        files[r["sha"]] = path
    if args.stage == "decode":
        return transcribe(files, out)
    if args.stage == "render":
        return render(read("plan.json"), out)
    if args.stage == "rescore":
        return transcribe(
            {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in out.glob("*.wav")},
            out,
        )
    from arabic_semantic import triage

    small, base = read("asr.json"), read("base.json")
    plan = triage(records, small, base)
    if args.stage == "plan":
        save(out / "plan.json", plan)
        print("Passages", len(plan), "retry", sum(r["action"] == "retry" for r in plan))
        return
    if plan != read("plan.json"):
        raise ValueError("Baseline changed. Screen again.")
    select(plan, out, small, base)
    save(out / "selection.json", plan)
    print("Proposed for listening", sum(bool(x.get("proposed")) for x in plan))


def select(plan, out, small, base):
    import soundfile as sf

    from arabic_audit import audio_features
    from arabic_policy import endpoint
    from arabic_semantic import recommend
    from fleet import checked

    for r in plan:
        if r["action"] != "retry":
            continue
        options = []
        r["hashes"] = {}
        for j in (1, 2):
            p = out / filename(r, j)
            raw = p.read_bytes()
            key = hashlib.sha256(raw).hexdigest()
            r["hashes"][p.name] = key
            ok = not checked(raw, "passage", r["text"])[0] and not endpoint(
                sf.read(p)[0]
            )
            features = audio_features(raw) if ok else {}
            ok = (
                ok
                and not features["loop"]
                and 0.70 * r["span"] <= features["span_ms"] <= 1.35 * r["span"]
            )
            options.append((p.name, [small[key][0], base[key][0]], ok))
        r["options"] = options
        r["proposed"] = recommend(
            r["text"], r["reason"], r["baseline"], options, r["peer"]
        )


if __name__ == "__main__":
    main()
