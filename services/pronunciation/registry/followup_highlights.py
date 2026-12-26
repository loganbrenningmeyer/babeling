"""Listening page for word highlighting on clips that used to highlight as a whole.

Redoes a few finished paragraphs from the full follow-up with the current rules.
Writes only to consolidated/followup/highlights/.
    python followup_highlights.py
"""

import html
import json
import os
import random
from collections import defaultdict

import followup_holds as fh
import followup_listen as fl
from followup_holds import p

OUT = fl.ROOT / "highlights"
PER = 3  # clips per language in each group
GROUPS = {
    "Compressed words (check these most closely)": {"compressed_alignment"},
    "Pause and edge warnings": {
        "competing_pauses", "no_clear_pause", "short_pause", "weak_neighbor", "uncertain_edge"
    },
}


def pick(rng):
    """Random old whole-clip highlights of at least five words, several spares each."""
    found = defaultdict(list)
    for line in (fl.ROOT / "full" / "patches.jsonl").open():
        record = json.loads(line)
        for change in record.get("changes", []):
            clips = change["clips"]
            if len(clips) != 1 or not clips[0].get("coarse"):
                continue
            lo, hi = clips[0]["tokens"][0]
            for title, reasons in GROUPS.items():
                if clips[0].get("warning") in reasons and hi - lo >= 9:
                    found[title, record["page"][1]].append((record, change["index"], clips[0]))
    for items in found.values():
        rng.shuffle(items)
    return {k: v[: PER * 3] for k, v in found.items()}


def redo(record):
    (row,) = (
        r for r in fh.group_rows(record["page"][1], record["page"][0], record["page"][2])
        if r[1] == record["page"] and r[3]["location"][3] == record["par"]
    )
    return fh.process((*row, OUT))


def card(number, record, index, clip):
    book, lang, voice, page = record["page"]
    words = fl.words_for(dict(record=record, clip=clip))
    spans = " ".join(
        f'<span data-a="{w["tokens"][0]}" data-b="{w["tokens"][1]}">{html.escape(w["text"])}</span>'
        for w in words
    )
    path = OUT / "media" / clip["sha"][:2] / (clip["sha"] + ".m4a")
    p.require(p.digest(path.read_bytes()) == clip["sha"], "clip drift")
    cues = [[s / p.RATE, *t] for s, t in zip(clip["starts"], clip["tokens"])]
    shared = sum(
        sum(a <= w["tokens"][0] < b for w in words) > 1 for a, b in clip["tokens"]
    )
    tags = [clip["warning"], "Whisper timing" if clip["aligner"] == "whisper-base" else "MFA timing"]
    if shared:
        tags.append(f"{shared} shared highlight" + ("s" if shared > 1 else ""))
    ident = f'{book} · {voice} · page {page} · paragraph {record["par"]} · item {index}'
    choices = "".join(
        f'<label><input type="radio" name="v{number}" value="{v}"> {v}</label>'
        for v in ("follows well", "drifts or wrong word", "audio problem", "unsure")
    )
    audio = fl.audio(fl.wav(path)).replace("<audio ", '<audio class="clip" ')
    return f"""<section data-id="{html.escape(ident)}" data-tags="{', '.join(tags)}" data-cues='{json.dumps(cues)}'>
<h3>{number}. {fl.NAMES[lang]} <small>{html.escape(ident)}</small></h3>
<p class="tags">{' · '.join(tags)}</p>
<p class="words" dir="auto">{spans}</p>
{audio}
<div class="verdict">{choices}</div></section>"""


def main():
    os.umask(0o077)
    OUT.mkdir(exist_ok=True)
    fh.start(OUT)
    body, number = [], 0
    picked = pick(random.Random(5))
    for title in GROUPS:
        cards = []
        for lang in fl.NAMES:
            kept = 0
            for record, index, before in picked.get((title, lang), []):
                if kept == PER:
                    break
                after = redo(record)
                (change,) = (c for c in after["changes"] if c["index"] == index)
                if not change["recovered"] or len(change["clips"]) != 1:
                    continue
                clip = change["clips"][0]
                if clip["coarse"] or len(clip["starts"]) < 4:
                    continue
                p.require(clip["sha"] == before["sha"], "audio changed")
                number, kept = number + 1, kept + 1
                cards.append(card(number, record, index, clip))
        body += [f"<h2>{title} ({len(cards)})</h2>", *cards]
    head = fl.PAGE[: fl.PAGE.index("<h1>")].replace("Follow-up listening sample", "Word highlight check")
    tail = fl.PAGE[fl.PAGE.index("BODY") :]
    intro = """<h1>Word highlight check</h1>
<p>These clips used to highlight as a whole. Play each one and check that the yellow highlight
follows the voice. The audio itself is unchanged. Nothing here has been applied to live results.</p>
"""
    (OUT / "index.html").write_text(head + intro + tail.replace("BODY", "\n".join(body)))
    print(number, "clips,", OUT / "index.html")


if __name__ == "__main__":
    main()
