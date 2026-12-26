"""Render self-contained per-language evidence from the isolated PC rehearsal."""

import base64
import csv
import hashlib
import json
import re
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from difflib import SequenceMatcher
from html import escape
from pathlib import Path

NAMES = {"ja": "Japanese", "pt": "Brazilian Portuguese", "ko": "Korean", "ar": "Arabic"}
STYLE = """body{margin:0;background:#f7f6f0;color:#153d35;font:16px/1.6 system-ui}
main{max-width:910px;margin:auto;padding:50px 5%}h1{font:44px Georgia;margin:10px 0}
small{font-size:12px;letter-spacing:.05em;color:#50685f}article{margin:28px 0;padding:24px;border:1px solid #dadcd5;background:#fffefa;border-radius:18px}
p{font:23px/1.7 Georgia,serif}p[lang=ar]{font-size:29px;line-height:2}
section{display:grid;gap:20px;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr))}
audio{width:100%;display:block;margin:10px 0}summary{cursor:pointer;font-size:14px}aside{color:#a23f21}
details{overflow-wrap:anywhere}a{color:inherit}nav{display:flex;gap:10px;flex-wrap:wrap;margin:15px 0}nav a{padding:4px 10px;border:1px solid #ccd3c8;border-radius:8px;text-decoration:none}"""
SCRIPT = """<script>
document.addEventListener("play",e=>{for(const a of document.querySelectorAll("audio"))if(a!==e.target)a.pause()},true)
document.addEventListener("error",e=>{if(e.target.tagName==="AUDIO")e.target.nextElementSibling.textContent="Playback failed. Try another browser."},true)
</script>"""


def collect(folder, extra=()):
    from ja_stage import phonetic

    benchmark = folder.parents[1] / "stage2a" / folder.name / "benchmark.jsonl"
    plan = {
        (p["language"], p["step"]): p
        for p in map(json.loads, benchmark.read_bytes().splitlines())
    }

    for p in extra:
        k = p["language"], p["step"]
        if k in plan and plan[k] != p:
            raise ValueError("Benchmark conflict")
        plan[k] = p
    for path in sorted(folder.glob("*/trial.db")):
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            for lease, reason, master in db.execute(
                "select lease,reason,master from attempt where reason is not null"
            ):
                record = path.parent / (lease + ".json")
                if not record.exists():
                    raise ValueError("Missing transcript " + lease)
                row = json.loads(record.read_text())
                if row["lease"] != lease or row["rejection"] != reason:
                    raise ValueError("Receipt mismatch")
                p = plan[row["lang"], row["step"]]
                if row["text"] != p["spoken"] or row["voice"] not in p["budgets"]:
                    raise ValueError("Rehearsal source mismatch")
                if master:
                    clip = (
                        path.parent
                        / "masters"
                        / master[:2]
                        / master[2:4]
                        / (master + ".flac")
                    )
                    if hashlib.sha256(clip.read_bytes()).hexdigest() != master:
                        raise ValueError("Master drift")
                row["reading_similarity"] = row["similarity"]
                if row["lang"] == "ja":
                    heard = phonetic(row["heard"]) if row["heard"].strip() else ""
                    row["reading_similarity"] = round(
                        SequenceMatcher(
                            None, p["target"], heard, autojunk=False
                        ).ratio(),
                        3,
                    )
                yield row | {
                    "master": master,
                    "characters": len(row["text"]),
                    "file": str(record.with_suffix(".wav").relative_to(folder)),
                }


def render(folder, records=None):
    rows = sorted(
        collect(folder) if records is None else records,
        key=lambda r: (r["lang"], r["step"], r["voice"], r["attempt"]),
    )
    groups = defaultdict(lambda: defaultdict(list))
    with (folder / "results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            groups[row["lang"]][row["step"]].append(row)
    for lang, steps in groups.items():
        title = NAMES[lang]
        pieces = [
            f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
        <title>{title} · Listening Room</title><style>{STYLE}</style><main><small>BABELING　 /　 V2 GPU REHEARSAL</small>
        <h1>{title}</h1>Compare unprocessed recordings. Listen for missing words, repetitions and abrupt endings.
        Whisper transcripts are review aids and can contain mistakes.<nav>"""
        ]
        for step, items in steps.items():
            pieces.append(f'<a href="#s{step}">{items[0]["characters"]} chars</a>')
        pieces.append("</nav>")
        for step, items in steps.items():
            pieces.append(
                f'<article id="s{step}"><small>PROBE {step:02}　 /　 {items[0]["characters"]} CHARACTERS</small><p lang="{lang}" dir="auto">{escape(items[0]["text"])}</p><section>'
            )
            for r in items:
                data = base64.b64encode((folder / r["file"]).read_bytes()).decode()
                label = escape(r["voice"].replace("arSilma", ""))
                status = escape(r["rejection"])
                pieces.append(f'''<div><b>{label}</b> · {r["seconds"]:.1f}s <small>Take {r["attempt"] + 1}</small>
                <audio controls preload="metadata" src="data:audio/wav;base64,{data}"></audio><aside role="alert">{status}</aside>
                <details><summary>Whisper transcript</summary><div dir="auto" lang="{lang}">{escape(r["heard"])}</div></details></div>''')
            pieces.append("</section></article>")
        pieces.append("</main>" + SCRIPT + "</html>")
        page = "".join(pieces)
        clips = re.findall('src="data:audio/wav;base64,([^"]+)"', page)
        for src, item in zip(
            clips, (r for group in steps.values() for r in group), strict=True
        ):
            if (
                base64.b64decode(src, validate=True)
                != (folder / item["file"]).read_bytes()
            ):
                raise ValueError("Embedded waveform mismatch")
        (folder / (lang + ".html")).write_text(page)


if __name__ == "__main__":
    render(Path(sys.argv[1]))
