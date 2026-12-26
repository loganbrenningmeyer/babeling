"""Reconcile private trial receipts. Make small, portable listening pages."""

import base64
import csv
import hashlib
import io
import json
import sqlite3
import sys
import wave
from collections import defaultdict
from contextlib import closing
from difflib import SequenceMatcher
from html import escape
from pathlib import Path

import soundfile as sf

from ja_stage import phonetic

from .clauses import assemble
from .limit_report import normalize, score
from .trial_report import NAMES, SCRIPT, STYLE


def pcm(data):
    with wave.open(io.BytesIO(data)) as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype()) != (
            1,
            2,
            24000,
            "NONE",
        ):
            raise ValueError("Invalid PCM")
        if len(w.readframes(w.getnframes())) != 2 * w.getnframes():
            raise ValueError("Short recording")
        return w.getnframes() / 24000


def compare(p, heard):
    if p["language"] == "ja":
        a, b = p["target"], phonetic(heard) if heard else ""
    else:
        a, b = normalize(p["spoken"]), normalize(heard)
    tail, repeated = score(a, b)
    ratio = round(SequenceMatcher(None, a, b, autojunk=False).ratio(), 3)
    return ratio, tail, repeated, a[-20:], b[-20:]


def receipts(folder, plans, partial=False):
    data = {}
    history = []
    for path in sorted(folder.glob("*/trial.db")):
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            rows = db.execute("""select s.step,r.voice,r.lang,r.prompt,r.lookup,r.state,a.lease,a.master,a.number,a.reason,a.metrics
            from request r join sample s on r.id=s.id join attempt a on r.id=a.request
            where a.reason is not null order by s.step,r.voice,a.number""")
            for (
                step,
                voice,
                lang,
                prompt,
                k,
                state,
                lease,
                master,
                n,
                reason,
                metrics,
            ) in rows:
                p = plans[step]
                path_json = path.parent / (lease + ".json")
                if partial and not path_json.exists():
                    continue
                tr = json.loads(path_json.read_text())
                if (
                    (
                        tr["lang"],
                        tr["step"],
                        tr["voice"],
                        tr["lease"],
                        tr["text"],
                        tr["rejection"],
                        tr["attempt"],
                    )
                    != (lang, step, voice, lease, prompt, reason, n)
                    or prompt != p["spoken"]
                    or p["language"] != lang
                    or voice not in p["budgets"]
                ):
                    raise ValueError("Receipt drift")
                if p.get("lookups") and p["lookups"][voice] != k:
                    raise ValueError("Wrong profile")
                if master:
                    f = (
                        path.parent
                        / "masters"
                        / master[:2]
                        / master[2:4]
                        / (master + ".flac")
                    )
                    if hashlib.sha256(f.read_bytes()).hexdigest() != master:
                        raise ValueError("Master drift")
                file = path.parent / (lease + ".wav")
                raw = file.read_bytes()
                sec = pcm(raw)
                ratio, tail, rep, expected, actual = compare(p, tr["heard"])
                flags = []
                if reason:
                    flags.append(reason)
                if tail < 0.7:
                    flags.append("check ending")
                if rep:
                    flags.append("check repetition")
                if ratio < 0.8:
                    flags.append("check text")
                record = {
                    "step": step,
                    "lang": lang,
                    "voice": voice,
                    "source": p["source"],
                    "piece": p.get("piece", ""),
                    "attempt": n + 1,
                    "seconds": round(sec, 3),
                    "chars": len(prompt),
                    "accepted": bool(master),
                    "reason": reason,
                    "flags": ", ".join(flags),
                    "similarity": ratio,
                    "tail": tail,
                    "repeat": rep,
                    "expected": expected,
                    "ending": actual,
                    "heard": tr["heard"],
                    "prompt": prompt,
                    "file": str(file.relative_to(folder)),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "render_seconds": json.loads(metrics).get("seconds"),
                }
                history.append(record)
                if master or state == "quarantine":
                    data[step, voice] = record
    if not partial and set(data) != {
        (s, v) for s, p in plans.items() for v in p["budgets"]
    }:
        raise ValueError("Incomplete trial")
    return data, history


def complete_audio(folder, records):
    if len(records) == 1:
        return (folder / records[0][1]["file"]).read_bytes(), []
    if not all(r["accepted"] for _, r in records):
        return None, []
    waves = [sf.read(folder / r["file"], dtype="float32")[0] for _, r in records]
    y, points = assemble(waves, [p["pause"] for p, _ in records])
    out = io.BytesIO()
    sf.write(out, y, 24000, format="WAV", subtype="PCM_16")
    return out.getvalue(), [round(x / 24000, 2) for x in points]


def writecsv(path, rows):
    with path.open("w", newline="") as f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def page(title, body):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · Babeling</title><style>{STYLE}h1{{font-size:38px}} section{{align-items:start}} .note{{font-size:15px;color:#50685f}} button{{border:1px solid #ccd3c8;border-radius:18px;background:#eff5ef;padding:6px 12px;margin:4px;cursor:pointer;color:#153d35}}article:target{{border-color:#1f876b}}summary{{padding:5px}}div[role=alert]{{color:#a23f21}}</style><main><small>BABELING　 /　 GPU REHEARSAL</small><h1>{escape(title)}</h1>{body}</main>{SCRIPT}<script>document.querySelectorAll("audio").forEach(a=>{{a.addEventListener('error',()=>a.nextElementSibling.textContent='Playback failed. Try opening the file in Chrome.');const b=document.createElement("button");b.textContent="Last 6 seconds";b.onclick=()=>{{a.currentTime=Math.max(0,a.duration-6);a.play()}};a.nextElementSibling.after(b);}})</script></html>"""


def report(folder, partial=False):
    folder = folder.resolve()
    catalog = folder.parents[1] / "stage4g" / folder.name
    plans = {p["step"]: p for p in json.loads((folder / "plans.json").read_text())}
    groups = {}
    if any("piece" in p for p in plans.values()):
        groups = {g["id"]: g for g in json.loads((catalog / "groups.json").read_text())}
    data, history = receipts(folder, plans, partial)
    writecsv(folder / "attempts.csv", history)
    pages = defaultdict(list)
    clips = []
    buckets = defaultdict(list)
    for p in plans.values():
        buckets[p["source"] if "piece" in p else p["step"]].append(p)
    for k, parts in buckets.items():
        p = parts[0]
        lang = p["language"]
        joined = "piece" in p
        if not all((q["step"], v) in data for q in parts for v in p["budgets"]):
            continue
        g = groups[k] if joined else {}
        label = "Joined passages" if joined else "Long passages"
        loc = " + ".join(m["location"] for m in g["members"]) if joined else p["source"]
        text = g.get("text", p["spoken"])
        s = f'<article id="s{p["step"]}"><small>{escape(loc)}</small><p dir="auto" lang="{lang}">{escape(text)}</p><section>'
        for voice in p["budgets"]:
            records = [(q, data[q["step"], voice]) for q in parts]
            audio, joins = complete_audio(folder, records)
            status = (
                "Review" if all(r["accepted"] for _, r in records) else "Quarantined"
            )
            flags = sorted({x for _, r in records for x in r["flags"].split(", ") if x})
            heard = " ".join(r["heard"] for _, r in records)
            s += f"<div><b>{escape(voice)}</b> · {status}"
            if audio:
                secs = pcm(audio)
                s += f' · {secs:.1f}s<audio controls preload="metadata" src="data:audio/wav;base64,{base64.b64encode(audio).decode()}"></audio><div role="alert"></div>'
                if joins:
                    s += (
                        '<div class="note">Clause joins at '
                        + ", ".join(str(x) + "s" for x in joins)
                        + "</div>"
                    )
            else:
                s += "<aside>No complete take</aside>"
            if flags:
                s += "<aside>" + escape(" · ".join(flags)) + "</aside>"
            s += f'<details><summary>Whisper transcript</summary><div dir="auto">{escape(heard)}</div></details></div>'
            clips.append(
                {
                    "language": lang,
                    "category": label,
                    "step": p["step"],
                    "location": loc,
                    "voice": voice,
                    "status": status,
                    "seconds": round(secs, 2) if audio else "",
                    "flags": ", ".join(flags),
                    "joins": joins,
                    "sha256": hashlib.sha256(audio).hexdigest() if audio else "",
                }
            )
        pages[lang, label].append(s + "</section></article>")
    writecsv(folder / "results.csv", clips)
    writecsv(
        folder / "quarantine.csv", [r for r in clips if r["status"] == "Quarantined"]
    )
    index = [
        '<div class="note">Choose a section to compare both narrators. Each section works offline on its own.</div>'
    ]
    for (lang, label), cards in pages.items():
        size = 4 if label == "Long passages" else 8
        title = NAMES[lang] + " · " + label
        index.append("<h2>" + title + "</h2><nav>")
        for i in range(0, len(cards), size):
            prefix = f"{lang}-{label.split()[0].lower()}-{i // size + 1}.html"
            subset = cards[i : i + size]
            index.append(f'<a href="{prefix}">Passages {i + 1}–{i + len(subset)}</a>')
            intro = '<div class="note">Listen for omissions, repetition and abrupt endings. The transcript may be wrong. Quarantined clips are failed attempts shown for comparison only.</div>'
            (folder / prefix).write_text(page(title, intro + "".join(subset)))
        index.append("</nav>")
    (folder / "index.html").write_text(page("Listening room", "".join(index)))
    print(len(history), "attempts", len(clips), "playback entries")


if __name__ == "__main__":
    report(Path(sys.argv[1]), "--partial" in sys.argv)
