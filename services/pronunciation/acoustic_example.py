"""Local Listening Room regression example, outside the A.5.2 denominator."""

import argparse
import base64
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import soundfile as sf
from acoustic_edges import measure
from acoustic_first import (
    RATE,
    default,
    readonly,
    require,
    storage,
    times,
    waveform,
)
from registry import level


def run(out):
    store = storage()
    with closing(readonly(default)) as db:
        db.row_factory = sqlite3.Row
        rows = list(
            db.execute(
                """select j.id job,j.voice,j.sha master,j.bytes size,j.seconds,u.text from jobs j join units u on u.id=j.unit where j.state='accepted' and u.id=247581 and u.lang='es' order by j.voice"""
            )
        )
    examples = []
    for r in rows:
        require(
            r["text"]
            == "—¡Así no puedo beberlo! —dijo el muñeco, haciendo mil muecas.",
            "Changed example",
        )
        x = waveform(store, r)
        marks = times(x, "es", r["text"])
        result = measure(x, marks, {4})
        y, _ = level.process(x, RATE, [0] + [m[0] for m in marks[1:]], level.OPTIONS)
        edge = result["edges"]["4"]
        b = result["points"][4]
        choices = {"context": y, "onset": y[:b]}
        if "sample" in edge:
            mid = edge["sample"]
            choices.update(first=y[:mid], second=y[mid:])
        for name, clip in choices.items():
            sf.write(out / f"{r['job']}-{name}.wav", clip, RATE)
        examples.append(
            {**dict(r), "onset": b, **edge, "marks": marks, "samples": len(y)}
        )
        print(r["voice"], b, edge)
    (out / "example.json").write_text(
        json.dumps(examples, indent=2, ensure_ascii=False)
    )
    render(out, examples)


def player(out, name, label):
    data = base64.b64encode((out / name).read_bytes()).decode("ascii")
    return (
        f'<div><strong>{label}</strong><audio controls preload="metadata" '
        f'aria-label="{label}" data-path="{name}" src="data:audio/wav;base64,{data}"></audio></div>'
    )


def render(out, examples):
    cards = []
    for e in examples:
        info = (
            f"Quiet interval {e['quiet_ms']} ms · midpoint {(e['onset'] - e['sample']) / 24:+.0f} ms before the word mark"
            if "sample" in e
            else "Held for review · " + e["hold"].replace("_", " ")
        )
        players = "".join(
            player(out, f"{e['job']}-{k}.wav", v)
            for k, v in [
                ("context", "Both sentences"),
                ("onset", "First to word mark"),
                ("first", "First to pause"),
                ("second", "Second from pause"),
            ]
            if "sample" in e or k in ("context", "onset")
        )
        cards.append(
            f"<section><b>{e['voice']}</b><p>{info}</p><article>{players}</article></section>"
        )
    (out / "listen.html").write_text(
        """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Pinocchio · Cut review</title>
<style>body{font:16px system-ui;color:#153e35;background:#f7f5ef;max-width:850px;margin:5vh auto;padding:0 20px}h1{font:32px Georgia}section{background:white;border:1px solid #deded4;border-radius:14px;padding:18px;margin:16px 0}p{color:#495f56}article{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));gap:18px}strong{font-size:14px}audio{display:block;width:100%;margin-top:6px}</style>
<small>A.5.3 &nbsp; / &nbsp; PINOCCHIO &nbsp; / &nbsp; PAGE 94</small><h1>—¡Así no puedo beberlo! —dijo el muñeco, haciendo mil muecas.</h1>
<p>Compare the two endings for a stray “di-”. Then check that the second clip begins with the entire word “dijo”. Word marks use a fresh alignment. Pause cuts are listening candidates only.</p>"""
        + "".join(cards)
        + """<script>const clips=document.querySelectorAll('audio');for(const clip of clips)clip.onplay=()=>{for(const other of clips)if(other!==clip)other.pause()}</script>"""
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("destination", type=Path)
    run(p.parse_args().destination)
