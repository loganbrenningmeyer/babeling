"""Paired offline audition of the actual recovered AAC and its source FLAC."""

import base64
import io
import json
from html import escape

import av
import numpy as np

from hold_listen import GUIDE
from whisper_hold_trial import OUT, a, inputs, ir, p


def player(x, label, wavs):
    buf = io.BytesIO()
    p.sf.write(buf, x, p.RATE, format="WAV", subtype="PCM_16")
    data = buf.getvalue()
    decoded, s = p.sf.read(io.BytesIO(data))
    p.require(
        s == p.RATE
        and len(decoded) == len(x)
        and np.max(np.abs(np.clip(x, -1, 1) - decoded)) <= 1 / 32768 + 1e-7,
        "pcm mismatch",
    )
    wavs.append(data)
    return f'<div><b>{label}</b><audio controls preload="metadata" src="data:audio/wav;base64,{base64.b64encode(data).decode()}"></audio></div>'


def main():
    ir.init(OUT)
    report = json.loads((OUT / "summary.json").read_bytes())
    reviewed = {tuple(r["id"]) for r in report["previously_reviewed"]}
    rows = [r for r in map(json.loads, (OUT / "trial.jsonl").open()) if "clip" in r]
    source = {a.key(data): data[3] for data, _, _ in inputs()}
    selected = []
    for stage in (1, 2):
        for r in sorted(
            rows,
            key=lambda x: (
                tuple(x["id"]) not in reviewed,
                x["mode"] != "sentence",
                x["id"],
            ),
        ):
            if r["stage"] != stage or r["mode"] != "sentence":
                continue
            if tuple(r["id"]) in reviewed or not any(
                j["reason"] == r["reason"] and j["stage"] == stage for j in selected
            ):
                selected.append(r)
    wavs = []
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Italian cuts · Whisper trial</title><style>
    body{background:#f6f5ee;color:#18372f;max-width:930px;margin:40px auto;padding:0 5%;font:16px/1.55 system-ui}
    h1,h2,p{font-family:Georgia,serif;font-weight:400}h1{font-size:44px;line-height:1.05;margin:16px 0}h2{font-size:29px;margin:38px 0 14px}
    article{border:1px solid #d6dcd4;background:#fffefa;margin:18px 0;padding:22px;border-radius:14px}
    small,b{font:600 13px/1.5 system-ui;letter-spacing:.03em}small{color:#407062}p{font-size:22px;line-height:1.58;margin:14px 0}
    mark{background:#ffe0a1;color:#302411}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,305px),1fr));gap:14px}
    audio{width:100%;height:44px;margin-top:5px}nav{display:flex;gap:12px;margin-top:20px}a{color:#175449}output{color:#a1240b}
    </style><small>BABELING　 /　 ITALIAN LISTENING ROOM</small><h1>Do the cuts sound clean?</h1>
    Play each isolated sentence first. Compare its first and last sounds with the amber text in the full recording. Listen for a clipped syllable, an extra word or a breath cut in half. The source and the processed cut can differ in loudness.
    <nav><a href="#s1">01 · Strict fallback</a><a href="#s2">02 · Sentence cues</a></nav>"""
    prev = 0
    for r in selected:
        stage = r["stage"]
        if stage != prev:
            html += (
                f'<h2 id="s{stage}">'
                + (
                    "01 · Whisper Base with existing checks"
                    if stage == 1
                    else "02 · Short word cues replaced by sentence highlighting"
                )
                + "</h2>"
            )
            prev = stage
        name, i = r["id"]
        row = source[name]
        item = row["sentences"][i - len(row["words"])]
        campaign, j, h = p.candidate(item)
        path = p.review.stores[campaign] / h[:2] / h[2:4] / (h + ".flac")
        p.require(h == p.digest(path.read_bytes()), "source drift")
        x, s = p.sf.read(path)
        t = (
            ir.receipts[campaign]
            .execute(
                "select text from jobs j join units u on j.unit=u.id where j.id=? and j.sha=?",
                (j, h),
            )
            .fetchone()[0]
        )
        phrase = item.get("text", t)
        p.require(t.count(phrase) == 1 and s == p.RATE, "text drift")
        clip = r["clip"]
        sha = clip["sha"]
        file = OUT / "media" / sha[:2] / (sha + ".m4a")
        p.require(p.digest(file.read_bytes()) == sha, "clip drift")
        with av.open(str(file)) as f:
            y = np.concatenate(
                [frame.to_ndarray().ravel() for frame in f.decode(audio=0)]
            )[: clip["samples"]]
        p.require(len(y) == clip["samples"], "cut duration")
        book, _, voice, num = r["page"]
        label = (
            "Previously reviewed source"
            if tuple(r["id"]) in reviewed
            else "Additional sample"
        )
        method = "Whisper Base" if clip["timeline"] == "whisper-base" else "MFA"
        html += f"<article><b>{GUIDE[r['reason']][0]} · {method}</b><br><small>{escape(book.replace('-', ' ').title())} · p. {num} · {voice} · {label}</small>"
        html += (
            '<p lang="it">'
            + escape(t).replace(escape(phrase), "<mark>" + escape(phrase) + "</mark>")
            + "</p><section>"
        )
        html += (
            player(y, "Recovered sentence", wavs)
            + player(x, "Original recording", wavs)
            + "</section><output></output></article>"
        )
    html += """<script>
    document.addEventListener('play',e=>{for(const a of document.querySelectorAll('audio'))if(a!==e.target)a.pause()},true);
    for(const a of document.querySelectorAll('audio')){function fail(){a.closest('article').querySelector('output').textContent='Audio failed to load.'}a.onerror=fail;if(a.error)fail()}
    </script></html>"""
    path = OUT / "listen.html"
    path.write_text(html)
    for part, data in zip(
        path.read_text().split('src="data:audio/wav;base64,')[1:], wavs, strict=True
    ):
        p.require(
            base64.b64decode(part.split('"')[0], validate=True) == data,
            "embedded bytes changed",
        )
    (OUT / "samples.json").write_text(json.dumps(selected, indent=2))
    print(path, len(selected))


if __name__ == "__main__":
    main()
