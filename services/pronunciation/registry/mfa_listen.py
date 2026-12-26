"""Single-file paired cue viewer. Both timelines follow the identical raw WAV."""

import base64
import io
import json
from html import escape

from mfa_compare import OUT, WORD, group, worker


def main():
    jobs = json.loads((OUT / "jobs.json").read_bytes())
    align = dict(map(json.loads, (OUT / "mfa.jsonl").open()))
    probe = {h: w for h, _, w, _ in map(json.loads, (OUT / "probe.jsonl").open())}
    ids = [
        next(h for h in jobs if h.startswith(k))
        for k in ["70c4e5", "d36b2a", "35679e", "d283d6", "82843b"]
    ]
    ids.extend(
        next(
            h
            for h in probe
            if jobs[h][0][:2] == l and 90 < len(jobs[h][1]) < 230 and h in align
        )
        for l in ["de", "fr"]
    )
    body = """<!doctype html><html lang="en"><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
    <title>Listening Room · Word timing</title>
    <style>body{max-width:900px;margin:4vw auto;background:#f6f5ee;color:#143b35;padding:0 4%;font:16px/1.55 system-ui}article{background:white;margin:25px 0;border-radius:18px;padding:24px}audio{width:100%;margin:14px 0}p{font:21px/1.65 Georgia;margin:4px 0 16px}small,b{font:600 13px system-ui;letter-spacing:.06em}span.on{background:#ffd481;border-radius:4px}h1{font:40px Georgia;margin-bottom:5px}</style>
    <b>BABELING　 /　 LISTENING ROOM</b><h1>Word timing comparison</h1>
    One original recording drives both rows. Watch where the highlights land as speech resumes and through fast phrases. The shaded word follows the most recent onset until the next one.</html>""".replace(
        "</html>", ""
    )
    for h in ids:
        v, t = jobs[h]
        x, s = worker.sf.read(OUT / "input" / v[:4] / v / (h + ".flac"))
        buf = io.BytesIO()
        worker.sf.write(buf, x, s, format="WAV", subtype="PCM_16")
        body += f'<article><b>{v}　/　{h[:8]}</b><audio controls preload="metadata" src="data:audio/wav;base64,{base64.b64encode(buf.getvalue()).decode()}"></audio>'
        w = probe.get(h) or worker.marks_for(x, v[:2], t)
        for name, marks in [("Whisper Base", w), ("MFA 3.4.5", group(t, align[h]))]:
            body += f"<small>{name}</small><p>"
            last = 0
            for m, (a, _, _) in zip(WORD.finditer(t), marks, strict=True):
                body += (
                    escape(t[last : m.start()])
                    + f'<span data-start="{a}">{escape(m[0])}</span>'
                )
                last = m.end()
            body += escape(t[last:]) + "</p>"
        body += "</article>"
    body += """<script>
    const players=[...document.querySelectorAll('audio')];
    for(const player of players){
      const rows=[...player.parentElement.querySelectorAll('p')].map(p=>[...p.children]);
      let frame;
      function tick(){
        cancelAnimationFrame(frame);
        for(const row of rows){
          const t=row.findLast(n=>+n.dataset.start<=player.currentTime)?.dataset.start;
          for(const n of row)n.classList.toggle('on',!player.ended&&n.dataset.start===t);
        }
        if(!player.paused)frame=requestAnimationFrame(tick)
      }
      player.onplay=()=>{for(const other of players)if(other!==player)other.pause();tick()};
      player.onseeked=player.onended=tick;
    }</script></html>"""
    (OUT / "listen.html").write_text(body)


if __name__ == "__main__":
    main()
