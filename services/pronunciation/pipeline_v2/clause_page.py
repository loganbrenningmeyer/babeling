"""Self-contained blind listening test from isolated GPU trial receipts."""

import base64
import hashlib
import html
import io
import json
import random
import sqlite3
import sys
from pathlib import Path

import soundfile as sf

from fleet import clip

from .clauses import assemble


def player(x):
    buf = io.BytesIO()
    sf.write(buf, x, 24000, format="WAV", subtype="PCM_16")
    raw = buf.getvalue()
    encoded = base64.b64encode(raw).decode()
    if base64.b64decode(encoded) != raw:
        raise ValueError("Invalid embedding")
    return f'<audio controls preload="metadata" src="data:audio/wav;base64,{encoded}"></audio>'


def build(home):
    db = sqlite3.connect((home / "trial.db").resolve().as_uri() + "?mode=ro", uri=True)

    def read(i):
        t, state, master = db.execute(
            "select prompt,state,master from request where id=?", (i,)
        ).fetchone()
        if state != "review":
            raise ValueError((i, state))
        raw = clip(home / "masters", master).read_bytes()
        if hashlib.sha256(raw).hexdigest() != master:
            raise ValueError("Master drift")
        wave, sr = sf.read(io.BytesIO(raw))
        if sr != 24000:
            raise ValueError("Unexpected rate")
        return t, wave

    samples = json.loads((home / "samples.json").read_text())
    order = [i % 2 for i in range(len(samples))]
    random.Random(1234).shuffle(order)
    page = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>SILMA • Automatic pauses</title>
 <style>body{background:#f5f3ee;color:#133c35;font:17px/1.5 system-ui;margin:4% auto;max-width:920px;padding:0 18px}article{background:white;border-radius:18px;padding:22px;margin:20px 0}section{display:grid;grid-template-columns:1fr 1fr;gap:16px}audio{width:100%;margin-top:8px}p[dir]{font:25px/1.8 serif}summary{cursor:pointer;margin:14px 0}b,em{color:#88532a}label{display:inline-block;padding:6px}label:has(:checked){background:#dcefe4;border-radius:8px}button{background:#105c50;color:white;padding:12px;border:0;border-radius:8px;font:inherit;cursor:pointer}footer{position:sticky;bottom:0;background:#f5f3ee;padding:10px}small{float:right}@media(max-width:640px){section{grid-template-columns:1fr}}</style>
 <b>ARABIC &nbsp; / &nbsp; SILMA &nbsp; / &nbsp; V2</b><h1>Which reading sounds more natural?</h1>Compare the rhythm, voice and ending. Choose before revealing the automatic breaks. A and B change order across pairs. Export votes before closing."""
    for i, (sample, split) in enumerate(zip(samples, order, strict=True), 1):
        whole, *parts = [read(x) for x in sample["ids"]]
        joined, centers = assemble([x for _, x in parts], sample["pauses"])
        waves = [whole[1], whole[1]]
        waves[split] = joined
        loc = sample["parent"][0]
        book, number, *_ = loc.split(":")
        label = "AB"[split]
        page += f"""<article data-source="{html.escape(loc)}" data-voice="{sample["voice"]}" data-split="{label}"><small>{i} / {len(samples)}</small><b>{book.replace("-", " ").title()} · p. {number} · {sample["voice"][7:-2]}</b><p dir=rtl lang=ar>{html.escape(whole[0])}</p><section>"""
        for name, w in zip("AB", waves, strict=True):
            page += f"<div>{name} · {len(w) / 24000:.1f} s{player(w)}</div>"
        page += "</section>" + "".join(
            f'<label><input type=radio name="pair{i}" value="{v}">{v}</label>'
            for v in ("A", "B", "Tie", "Neither")
        )
        marked = " <em>│</em> ".join(html.escape(t) for t, _ in parts)
        page += f"<details><summary>Reveal methods and replay transitions</summary>{label} uses automatic breaks. {'AB'[1 - split]} is a single take.<p dir=rtl lang=ar>{marked}</p><section>"
        for j, c in enumerate(centers, 1):
            page += f"<div>Join {j} · {c / 24000:.1f} s{player(joined[max(0, c - 60000) : c + 60000])}</div>"
        page += "</section></details></article>"
    page += """<footer hidden><button>Export votes</button> <span></span></footer><script>
 const rows=[...document.querySelectorAll('article')],footer=document.querySelector('footer');
 footer.hidden=false;
 document.addEventListener('play',e=>document.querySelectorAll('audio').forEach(a=>{if(a!==e.target)a.pause()}),true);
 function votes(){return rows.map(r=>({...r.dataset,vote:r.querySelector(':checked')?.value||''}))}
 function count(){document.querySelector('footer span').textContent=votes().filter(r=>r.vote).length+' / '+rows.length+' rated'}
 document.onchange=count;count();
 document.querySelector('button').onclick=()=>{const a=document.createElement('a');a.download='silma-votes.json';a.href=URL.createObjectURL(new Blob([JSON.stringify(votes(),null,2)],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}
 </script></html>"""
    (home / "listen.html").write_text(page)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
