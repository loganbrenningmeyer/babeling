"""Pair the final failed originals with isolated high-budget renders."""

import base64
import csv
import hashlib
import io
import json
import sys
from html import escape
from pathlib import Path

import soundfile as sf

from .catalog_results import compare, page, pcm, writecsv
from .pt_retry import CAP, requests


def report(home):
    out = home / "pt-1280"
    plans = {p["step"]: p for p in json.loads((home / "plans.json").read_text())}
    with (home / "attempts.csv").open() as f:
        prior = {Path(r["file"]).stem: r for r in csv.DictReader(f)}
    rows = []
    articles = []
    for step, job in requests(home):
        k = job["id"]
        p = plans[step]
        old = prior[k]
        voice = job["items"][0][0]
        receipt = json.loads((out / f"{k}.json").read_text())
        m = receipt["metrics"]
        if (
            m["seed"] != job["seed"]
            or m["token_limit"] != CAP
            or m["options"]["split"]
            or receipt["step"] != step
        ):
            raise ValueError("Unpaired audio")
        article = f'<article id="s{step}-{voice[:7]}"><small>{escape(p["source"])}　 /　 {escape(voice[:7])}</small><p lang="pt">{escape(p["spoken"])}</p><section>'
        for label, path, heard, digest in [
            ("Original · 575", home / old["file"], old["heard"], old["sha256"]),
            (
                "Retry · 1,280",
                out / f"{k}.wav",
                (out / f"{k}.txt").read_text(),
                receipt["sha256"],
            ),
        ]:
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("Audio drift")
            sec = pcm(raw)
            ratio, tail, repeat, expected, ending = compare(p, heard)
            flags = []
            if label.startswith("Original"):
                flags.append("Reached limit")
            else:
                samples = sf.read(io.BytesIO(raw), dtype="int16")[0].astype("int32")
                if (
                    m["bad"] != [False]
                    or sec >= CAP / 12.5 - 0.15
                    or sec < sum(c.isalnum() for c in p["spoken"]) / 40
                    or (abs(samples) > 196).sum() < 2040
                    or (abs(samples) >= 32766).mean() > 0.01
                ):
                    flags.append("Waveform")
            if tail < 0.7:
                flags.append("Ending")
            if repeat:
                flags.append("Repetition")
            if ratio < 0.8:
                flags.append("Transcript")
            rows.append(
                {
                    "step": step,
                    "source": p["source"],
                    "voice": voice[:7],
                    "cap": 575 if label.startswith("Original") else CAP,
                    "seconds": round(sec, 2),
                    "similarity": ratio,
                    "tail": tail,
                    "flags": " / ".join(flags),
                    "sha256": digest,
                    "expected": expected,
                    "ending": ending,
                    "heard": heard,
                }
            )
            audio = base64.b64encode(raw).decode()
            article += f'<div><b>{label} tokens</b> · {sec:.2f} s<audio controls preload="metadata" src="data:audio/wav;base64,{audio}"></audio><aside role="alert"></aside><aside>{" · ".join(flags)}</aside><details><summary>Whisper transcript</summary>{escape(heard)}</details></div>'
        articles.append(article + "</section></article>")
    writecsv(out / "results.csv", rows)
    for n in range(0, len(articles), 4):
        (out / f"pt-{1 + n // 4}.html").write_text(
            page(
                "Portuguese · longer generation",
                '<div class="note">Same prompt, voice and seed. Listen for the last words and for any repeated phrases. Transcript checks are automated.</div>'
                + "".join(articles[n : n + 4])
                + """<script>for (const a of document.querySelectorAll("audio")) {
                const b=document.createElement("button");
                b.textContent="Play from 42 s";
                b.onclick=()=>{a.currentTime=42;a.play()};
                a.nextElementSibling.after(b);
                }</script>""",
            )
        )


if __name__ == "__main__":
    report(Path(sys.argv[1]).resolve())
