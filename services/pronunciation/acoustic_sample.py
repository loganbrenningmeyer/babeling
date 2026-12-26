"""Second-model spot check of paired cuts. Never promotes a result."""

import argparse
import html
import json
from collections import defaultdict
from pathlib import Path

import soundfile as sf
import torch
import whisper
from acoustic_first import BASE, RATE, align, records, require, storage, waveform
from acoustic_report import check, keyed
from registry import level
from scipy.signal import resample_poly


def words(text):
    return [s.casefold() for s in align.pattern.findall(text)]


def sample(out):
    jobs = keyed(out / "jobs.jsonl")
    processed = keyed(out / "processed.jsonl")
    marks = keyed(out / "marks.jsonl")
    pairs = defaultdict(list)
    for r in records(BASE / "isolation.jsonl"):
        for q in r["receipts"]:
            j = q["job"]
            if jobs[j]["state"] != "accepted":
                continue
            d = check(jobs[j], marks[j], processed[j], r)
            if d["action"] == "listen":
                pairs[
                    j, tuple(r["location"]), tuple(r["atomic_tokens"] or r["tokens"])
                ].append({**r, **d})
    by_voice = defaultdict(dict)
    for (j, loc, _), rows in pairs.items():
        if len(rows) != 2:
            continue
        a, b = sorted(rows, key=lambda r: r["tokens"])
        job = jobs[j]
        if (
            a["range"][0] != 0
            or a["range"][1] != b["range"][0]
            or b["range"][1] != processed[j]["samples"]
            or a["tokens"][1] != b["tokens"][0]
        ):
            continue
        if min(len(words(t["text"])) for t in [a, b]) < 3:
            continue
        cut = processed[j]["edges"][str(b["word_span"][0])]
        by_voice[job["voice"]][job["master"]] = (cut["quiet_ms"], j, a, b)
    torch.set_num_threads(2)
    model = whisper.load_model(
        str(Path.home() / ".cache/whisper/small.pt"), device="cpu"
    )
    store = storage()
    dest = out / "sample"
    dest.mkdir(exist_ok=True)
    rows = []
    for voice, options in sorted(by_voice.items()):
        ordered = sorted(options.values())
        for idx in sorted({0, len(ordered) // 2}):
            ms, j, a, b = ordered[idx]
            job = jobs[j]
            if (dest / f"{j}.json").exists():
                rows.append(json.loads((dest / f"{j}.json").read_text()))
                continue
            x = waveform(store, job)
            y, _ = level.process(
                x, RATE, [0] + [m[0] for m in marks[j]["marks"][1:]], level.OPTIONS
            )
            require(len(y) == processed[j]["samples"], "Changed timeline")
            row = {
                "voice": voice,
                "lang": job["lang"],
                "master": job["master"],
                "job": j,
                "location": a["location"],
                "pause_ms": ms,
                "selection": "shortest" if idx == 0 else "median",
                "clips": [],
            }
            for k, (start, end), expected in [
                ("context", [0, len(y)], job["text"]),
                ("left", a["range"], a["text"]),
                ("right", b["range"], b["text"]),
            ]:
                wav = y[start:end]
                path = f"{j}-{k}.wav"
                sf.write(dest / path, wav, RATE)
                hypothesis = model.transcribe(
                    resample_poly(wav, 2, 3).astype("float32"),
                    language=job["lang"],
                    fp16=False,
                    temperature=0,
                    condition_on_previous_text=False,
                )["text"].strip()
                row["clips"].append(
                    {"path": path, "expected": expected, "asr": hypothesis}
                )
            full, left, right = row["clips"]
            edge = words(left["expected"])[-2:] + words(right["expected"])[:2]
            heard = words(left["asr"])[-2:] + words(right["asr"])[:2]
            full_words = words(full["asr"])
            row["edge_match"] = heard == edge
            row["context_match"] = any(
                full_words[i : i + 4] == edge for i in range(len(full_words))
            )
            rows.append(row)
            (dest / f"{j}.json").write_text(
                json.dumps(row, ensure_ascii=False, indent=2)
            )
            print(voice, j, ms, row["context_match"], row["edge_match"])
    (out / "sample.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    cards = []
    for r in sorted(rows, key=lambda r: (r["edge_match"], r["voice"])):
        components = []
        for label, clip in zip(("Context", "Left", "Right"), r["clips"], strict=True):
            components.append(
                f"""<p><button data-src="sample/{clip["path"]}">{label}</button> {html.escape(clip["expected"])}<br><small>ASR &nbsp; {html.escape(clip["asr"])}</small></p>"""
            )
        cards.append(
            f"""<section><b>{html.escape(r["voice"])} · {r["pause_ms"]} ms · {"Edge words match" if r["edge_match"] else "Check edge words"}</b>{"".join(components)}</section>"""
        )
    (out / "sample.html").write_text(
        """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Listening checks</title><style>body{margin:4vh auto;padding:0 18px;max-width:850px;color:#183f39;background:#f8f6f0;font:17px/1.5 Georgia}section{padding:20px;margin:16px 0;border-radius:16px;background:white}button{background:#195449;color:white;border:0;border-radius:8px;padding:8px 12px;cursor:pointer}b,small{font:14px system-ui}b{font-weight:700}small{color:#627269}audio{width:100%;position:sticky;top:0}</style><h1>Listening checks</h1><p>Check for a missing word or a syllable from the other sentence. The speech model checks two words on each side and can make transcription mistakes.</p><audio controls></audio>"""
        + "".join(cards)
        + """<script>const player=document.querySelector('audio');document.querySelectorAll('button').forEach(b=>b.onclick=()=>{player.src=b.dataset.src;player.play()})</script>"""
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("destination", type=Path)
    sample(p.parse_args().destination)
