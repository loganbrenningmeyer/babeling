"""Blind A/B page: MFA cut against Whisper cut where the two disagree on a word onset.

Reads the sample-1 follow-up patches. Writes only to consolidated/followup/ab/.
The page does not say which side is which. key.json does.
    python followup_ab.py
"""

import html
import json
import os
import random

import followup_holds as fh
import followup_listen as fl
import minimal_holds as mh
from followup_holds import p

SAMPLE = fl.ROOT / "sample-1"
OUT = fl.ROOT / "ab"
GAP = 0.4


def estimated_cuts():
    for record in map(json.loads, (SAMPLE / "patches.jsonl").open()):
        for change in record.get("changes", []):
            if len(change["clips"]) == 1 and fl.estimated(change["clips"][0]):
                yield record, change, change["clips"][0]


def load(record, change, clip, roots):
    """The item, transcript and recording behind one recovered cut."""
    book, lang, voice, page = record["page"]
    h = clip["master"]
    for root, db in zip(roots, fh.receipts.values()):
        master = root / h[:2] / h[2:4] / (h + ".flac")
        hit = db.execute(
            "select u.text from jobs j join units u on j.unit=u.id where j.sha=? and j.voice=?",
            (h, voice),
        ).fetchone()
        if hit and master.is_file():
            break
    else:
        raise ValueError("No receipt for " + h)
    p.require(p.digest(master.read_bytes()) == h, "master drift")
    (row,) = p.query(f"""select mapping from audio_current_selection where batch='{record["batch"]}'
      and book='{book}' and lang='{lang}' and voice='{voice}' and page={int(page)} and par={int(record["par"])}""")
    item = (row["sentences"] + [row["paragraph"]])[change["index"] - len(row["words"])]
    campaign = ("original", "sentence-v1")[roots.index(root)]
    return dict(row=row, item=item, ref=(campaign, 0, h), text=hit[0], master=master,
                voice=voice, lang=lang)


def onset_gap(case, clip):
    """Largest MFA to Whisper onset difference over the estimated edges."""
    span = p.locate(case["text"], case["item"]["text"])
    mfa = p.provider.get(clip["master"], case["voice"], case["text"])[0]
    audio, _ = p.sf.read(case["master"])
    whisper = p.marks_for(audio, case["lang"], case["text"])
    p.require(len(mfa) == len(whisper), "word_count")
    return max(
        abs(whisper[k][0] - mfa[k][0])
        for k, edge in zip(span, clip["checked_edges"])
        if edge.get("method") == "aligned_midpoint"
    )


def whisper_cut(case):
    line = mh.oa.timeline(case["ref"], case["voice"], case["text"], mh.oa.W)
    return mh.coarse(case["item"], case["ref"], case["text"], line, "onset_disagreement")


def path_for(root, clip):
    path = root / "media" / clip["sha"][:2] / (clip["sha"] + ".m4a")
    p.require(p.digest(path.read_bytes()) == clip["sha"], "clip drift")
    return path


def card(number, record, change, case, sides):
    book, _, voice, page = record["page"]
    ident = f'{book} · {voice} · page {page} · paragraph {record["par"]} · item {change["index"]}'
    lo, hi = case["item"]["tokens"]
    words = " ".join(w["text"] for w in case["row"]["words"] if lo <= w["tokens"][0] < hi)
    players = "".join(
        f'<p class="label">{side}</p>'
        + (fl.audio(fl.wav(path)) if path else "<p>This version could not be cut.</p>")
        for side, path in sides
    )
    choices = "".join(
        f'<label><input type="radio" name="v{number}" value="{v}"> {v}</label>'
        for v in ("A better", "B better", "both good", "neither")
    )
    return f"""<section data-id="{html.escape(ident)}">
<h3>{number}. {fl.NAMES[case["lang"]]} <small>{html.escape(ident)}</small></h3>
<p class="words" dir="auto">{html.escape(words)}</p>
{players}
<p class="label">Full source recording</p>{fl.audio(fl.wav(case["master"]))}
<div class="verdict">{choices}</div></section>"""


def page(body):
    start = fl.PAGE.index("<style>")
    style = fl.PAGE[start : fl.PAGE.index("</style>") + 8]
    return f"""<!doctype html><meta charset="utf-8"><title>Cut comparison</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
{style}
<h1>Which cut is better?</h1>
<p>Each sentence is cut two ways from the same recording. Listen for missing sounds and for speech
carried over from a neighbouring sentence. Which side is which changes from item to item.</p>
{body}
<h2>Your verdicts</h2><p><button id="copy">Collect verdicts</button> Then copy the text and paste it into the chat.</p>
<textarea id="out" readonly></textarea>
<script>
const clips=[...document.querySelectorAll('audio')];
clips.forEach(a=>a.addEventListener('play',()=>clips.forEach(b=>b!==a&&b.pause())));
clips.forEach(a=>a.addEventListener('error',()=>a.insertAdjacentHTML('afterend','<p role="alert">This clip failed to play.</p>')));
document.getElementById('copy').onclick=()=>{{
  const rows=[...document.querySelectorAll('section')].flatMap((s,i)=>{{const v=s.querySelector('input:checked');
    return v?[`${{i+1}}. ${{v.value}} | ${{s.dataset.id}}`]:[]}});
  const out=document.getElementById('out');out.value=rows.join('\\n')||'No verdicts selected yet.';out.select()}};
</script>
"""


def main():
    os.umask(0o077)
    OUT.mkdir(exist_ok=True)
    fh.start(SAMPLE)
    p.OUT = OUT  # New Whisper cuts and cached marks stay out of the sample.
    roots, rng = fl.stores(), random.Random(3)
    flagged, checked = [], 0
    for record, change, clip in estimated_cuts():
        case = load(record, change, clip, roots)
        checked += 1
        gap = onset_gap(case, clip)
        if gap > GAP:
            flagged.append((record, change, clip, case, gap))
    rng.shuffle(flagged)
    body, key = [], []
    for number, (record, change, clip, case, gap) in enumerate(flagged, 1):
        versions = {"mfa": path_for(SAMPLE, clip)}
        try:
            versions["whisper"], error = path_for(OUT, whisper_cut(case)), None
        except ValueError as exc:
            versions["whisper"], error = None, str(exc)
        order = ["mfa", "whisper"]
        rng.shuffle(order)
        body.append(card(number, record, change, case, [(s, versions[m]) for s, m in zip("AB", order)]))
        key.append(dict(number=number, A=order[0], B=order[1], lang=case["lang"],
                        gap=round(gap, 2), whisper_error=error))
    (OUT / "key.json").write_text(json.dumps(key, indent=1))
    (OUT / "index.html").write_text(page("\n".join(body)))
    errors = [k["whisper_error"] for k in key if k["whisper_error"]]
    print(f"{checked} estimated cuts checked, {len(flagged)} flagged, "
          f"{len(errors)} without a Whisper cut {errors}")
    print(OUT / "index.html")


if __name__ == "__main__":
    main()
