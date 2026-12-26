"""Portable listening check for the two Arabic Gatsby receipts."""

import base64
import csv
import hashlib
import json
import sys
from html import escape
from pathlib import Path

from .catalog_results import complete_audio, page, pcm, writecsv


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def build(h):
    out = h / "new-york"
    out.mkdir(exist_ok=True)
    plans = {p["step"]: p for p in json.loads((h / "plans.json").read_text())}
    pairs = [
        r
        for r in read(h / "results.csv")
        if r["language"] == "ar"
        and r["location"].startswith("the-great-gatsby:6:0:1 +")
        and r["flags"] == "check ending"
    ]
    attempts = read(h / "attempts.csv")
    clips = []
    panels = ["", ""]
    transcripts = ""
    if len(pairs) != 2:
        raise ValueError("Expected both voices")
    for result in pairs:
        voice = result["voice"]
        name = {"arSilmaOmarV2": "Omar", "arSilmaStudioV2": "Studio"}[voice]
        first = int(result["step"])
        group = plans[first]["source"]
        records = sorted(
            [
                (plans[int(r["step"])], r)
                for r in attempts
                if r["source"] == group
                and r["voice"] == voice
                and r["accepted"] == "True"
            ],
            key=lambda pair: pair[0]["piece"],
        )
        focus = records[0][1]
        if (
            focus["prompt"] != plans[first]["spoken"]
            or "نِيُويُورْك" not in focus["prompt"]
        ):
            raise ValueError("Wrong passage")
        full, _joins = complete_audio(h, records)
        for i, (raw, receipt) in enumerate(
            [((h / focus["file"]).read_bytes(), focus), (full, result)]
        ):
            if hashlib.sha256(raw).hexdigest() != receipt["sha256"]:
                raise ValueError("Audio mismatch")
            clips.append({"voice": name, "sha256": receipt["sha256"]})
            audio = base64.b64encode(raw).decode()
            panels[i] += (
                f'<div><b>{name}</b> · {pcm(raw):.1f} s<audio controls preload="metadata" src="data:audio/wav;base64,{audio}"></audio><aside role="alert"></aside></div>'
            )
        transcripts += (
            f'<b>{name}</b><p dir="rtl" lang="ar">{escape(focus["heard"])}</p>'
        )
    prompt = escape(focus["prompt"]).replace("نِيُويُورْك", "<mark>نِيُويُورْك</mark>")
    html = page(
        "New York · نيويورك",
        f"""<style>main{{max-width:850px;padding-top:24px}}mark{{background:#fae4a1;color:inherit;border-radius:5px}}p[lang=ar]{{line-height:1.9;margin:10px 0}}article{{margin:14px 0}}h2{{margin:0;font-size:18px}}</style>
    <div class="note">The Great Gatsby · Page 6 · Arabic<br>Listen for “east of New York” and the words that follow. Both clips end at a planned clause break.</div>
    <article><h2>Flagged clause</h2><p dir="rtl" lang="ar">{prompt}</p><section>{panels[0]}</section></article>
    <article><h2>Full passage</h2><div class="note">The same opening with the next clause connected.</div><section>{panels[1]}</section></article>
    <details><summary>Reveal Whisper transcripts</summary>{transcripts}</details>""",
    )
    (out / "new-york.html").write_text(html)
    writecsv(out / "results.csv", clips)


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve())
