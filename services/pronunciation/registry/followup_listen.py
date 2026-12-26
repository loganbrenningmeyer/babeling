"""Standalone listening page for a follow-up sample: estimated cuts and Whisper timings.

Audio is embedded as PCM WAV. Writes consolidated/followup/listening/index.html.
    python followup_listen.py
"""

import base64
import html
import json
import os
import random
import sqlite3
import subprocess
from collections import defaultdict
from pathlib import Path

from followup_holds import p

ROOT = p.HOME / "followup"
NAMES = {"de": "German", "en": "English", "es": "Spanish", "fr": "French", "it": "Italian"}


def stores():
    return [
        Path(next(iter(q))[0])
        for q in (
            sqlite3.connect((p.HOME / (c + ".db")).as_uri() + "?mode=ro", uri=True)
            .execute("select value from meta where key='store'")
            for c in ("original", "sentence-v1")
        )
    ]


def wav(path):
    """Decode to 16-bit PCM WAV bytes."""
    data = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-c:a", "pcm_s16le",
         "-fflags", "+bitexact", "-f", "wav", "pipe:1"]
    )
    # A piped WAV has unknown sizes in its header. Fill them in.
    at = data.index(b"data") + 4
    size = len(data) - at - 4
    return (data[:4] + (len(data) - 8).to_bytes(4, "little") + data[8:at]
            + size.to_bytes(4, "little") + data[at + 4:])


def audio(data):
    return ('<audio controls preload="metadata" src="data:audio/wav;base64,'
            + base64.b64encode(data).decode() + '"></audio>')


def candidates(name, keep):
    """Recovered single clips from a sample, one per audio file."""
    seen = set()
    for record in map(json.loads, (ROOT / name / "patches.jsonl").open()):
        for change in record.get("changes", []):
            if len(change["clips"]) != 1:
                continue
            clip = change["clips"][0]
            if clip["sha"] not in seen and keep(clip):
                seen.add(clip["sha"])
                yield dict(record=record, change=change, clip=clip, sample=name)


def balanced(items, per_language, rng, order=lambda x: 0):
    groups = defaultdict(list)
    for item in items:
        groups[item["record"]["page"][1]].append(item)
    out = []
    for lang in sorted(groups):
        rng.shuffle(groups[lang])
        out += sorted(groups[lang], key=order)[:per_language]
    return out


def estimated(clip):
    edges = clip.get("checked_edges") or []
    return [side for side, e in zip(("start", "end"), edges) if e.get("method") == "aligned_midpoint"]


def words_for(item):
    r = item["record"]
    book, lang, voice, page = r["page"]
    (row,) = p.query(f"""select mapping from audio_current_selection where batch='{r["batch"]}'
      and book='{book}' and lang='{lang}' and voice='{voice}' and page={int(page)} and par={int(r["par"])}""")
    lo = min(a for a, _ in item["clip"]["tokens"])
    hi = max(b for _, b in item["clip"]["tokens"])
    return [w for w in row["words"] if lo <= w["tokens"][0] < hi]


def card(number, item, roots):
    clip, record = item["clip"], item["record"]
    book, lang, voice, page = record["page"]
    path = next(
        f for d in (ROOT / item["sample"], p.HOME / "mfa-only")
        if (f := d / "media" / clip["sha"][:2] / (clip["sha"] + ".m4a")).is_file()
    )
    p.require(p.digest(path.read_bytes()) == clip["sha"], "clip drift")
    h = clip["master"]
    master = next(f for d in roots if (f := d / h[:2] / h[2:4] / (h + ".flac")).is_file())
    p.require(p.digest(master.read_bytes()) == h, "master drift")
    words = words_for(item)
    spans = " ".join(
        f'<span data-a="{w["tokens"][0]}" data-b="{w["tokens"][1]}">{html.escape(w["text"])}</span>'
        for w in words
    )
    cues = [[s / p.RATE, *t] for s, t in zip(clip["starts"], clip["tokens"])]
    tags = []
    if sides := estimated(clip):
        tags.append("estimated " + " and ".join(sides))
    if clip["aligner"] == "whisper-base":
        tags.append("Whisper timing")
    tags.append("whole-clip highlight" if clip.get("coarse") else "word highlight")
    tags.append("cut from recording" if clip["bounds"] else "whole recording")
    ident = f'{book} · {voice} · page {page} · paragraph {record["par"]} · item {item["change"]["index"]}'
    full = (f'<p class="label">Full source recording, for comparison</p>{audio(wav(master))}'
            if clip["bounds"] else "")
    choices = "".join(
        f'<label><input type="radio" name="v{number}" value="{v}"> {v}</label>'
        for v in ("good", "clipped or extra speech", "highlight off", "unsure")
    )
    return f"""<section data-id="{html.escape(ident)}" data-tags="{', '.join(tags)}" data-cues='{json.dumps(cues)}'>
<h3>{number}. {NAMES[lang]} <small>{html.escape(ident)}</small></h3>
<p class="tags">{' · '.join(tags)}</p>
<p class="words" dir="auto">{spans}</p>
<p class="label">Recovered clip (held before as {html.escape(item["change"]["previous"])})</p>{audio(wav(path)).replace('<audio ', '<audio class="clip" ')}
{full}
<div class="verdict">{choices}</div></section>"""


PAGE = """<!doctype html><meta charset="utf-8"><title>Follow-up listening sample</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{color-scheme:light dark}body{font:16px system-ui;max-width:46rem;margin:2rem auto;padding:0 1rem}
section{border:1px solid #8886;border-radius:8px;padding:0 1rem 1rem;margin:1rem 0}
small,.label,.tags{font-size:.8rem;font-weight:400;opacity:.7}audio{width:100%}
.words{font-size:1.25rem;line-height:1.7}.on{background:#fc3;color:#000;border-radius:3px}
.verdict label{margin-right:1rem;white-space:nowrap}textarea{width:100%;height:8rem}
</style>
<h1>Follow-up listening sample</h1>
<p>Listen for speech that is cut off or carried over from the next sentence. Where word highlighting
is shown, check that it follows the voice. Nothing here has been applied to live results.</p>
BODY
<h2>Your verdicts</h2><p><button id="copy">Collect verdicts</button> Then copy the text and paste it into the chat.</p>
<textarea id="out" readonly></textarea>
<script>
const clips=[...document.querySelectorAll('audio')];
clips.forEach(a=>a.addEventListener('play',()=>clips.forEach(b=>b!==a&&b.pause())));
clips.forEach(a=>a.addEventListener('error',()=>a.insertAdjacentHTML('afterend','<p role="alert">This clip failed to play.</p>')));
document.querySelectorAll('section').forEach(s=>{
  const a=s.querySelector('.clip'),cues=JSON.parse(s.dataset.cues),words=[...s.querySelectorAll('span')];
  const paint=()=>{let cue=null;if(!a.paused)for(const c of cues)if(c[0]<=a.currentTime)cue=c;
    words.forEach(w=>w.classList.toggle('on',!!cue&&+w.dataset.a>=cue[1]&&+w.dataset.a<cue[2]));
    if(!a.paused)requestAnimationFrame(paint)};
  ['play','pause','ended','seeked'].forEach(e=>a.addEventListener(e,paint));
});
document.getElementById('copy').onclick=()=>{
  const rows=[...document.querySelectorAll('section')].flatMap((s,i)=>{const v=s.querySelector('input:checked');
    return v?[`${i+1}. ${v.value} | ${s.dataset.tags} | ${s.dataset.id}`]:[]});
  const out=document.getElementById('out');out.value=rows.join('\\n')||'No verdicts selected yet.';out.select()};
</script>
"""


def main():
    os.umask(0o077)
    rng = random.Random(1)
    cuts = balanced(
        candidates("sample-1", lambda c: c.get("aligner") == "mfa345" and c["bounds"] and estimated(c)), 4, rng
    )
    # Word-level Whisper timings first, since those are the ones to judge.
    whisper = balanced(
        candidates("whisper-check", lambda c: c.get("aligner") == "whisper-base"), 3, rng,
        order=lambda x: bool(x["clip"].get("coarse")),
    )
    roots = stores()
    body, number = [], 0
    for title, items in (("Estimated cut points", cuts), ("Whisper timings", whisper)):
        body.append(f"<h2>{title} ({len(items)})</h2>")
        for item in items:
            number += 1
            body.append(card(number, item, roots))
    out = ROOT / "listening"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(PAGE.replace("BODY", "\n".join(body)))
    print(len(cuts), "estimated cuts,", len(whisper), "Whisper clips,", out / "index.html")


if __name__ == "__main__":
    main()
