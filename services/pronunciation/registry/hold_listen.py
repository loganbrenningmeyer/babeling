"""Standalone listening guide to the pinned Italian independent-cut replay."""

import base64
import io
import json
from collections import defaultdict
from html import escape
from pathlib import Path

import numpy as np

import italian_render as ir
import reassess_italian as replay
from italian_render import p

OUT = replay.OUT / "listening"
RATE = p.RATE


def cases():
    ir.init()
    blocked = {
        h
        for h, x in json.loads((replay.BASE / "phone-check.json").read_bytes()).items()
        if not x["phones"]
    }
    missing = {
        json.loads(line)["master"]
        for line in (replay.BASE / "alignment-failures.jsonl").read_text().splitlines()
    }
    result = defaultdict(list)
    for record in replay.cohort():
        _batch, page, _manifest, row, _, _ = record
        patch = json.loads((replay.PATCH / replay.key(record)).read_bytes())
        items = row["words"] + row["sentences"] + [row["paragraph"]]
        for d in patch["changes"]:
            item = items[d["index"]]
            c, j, h = p.candidate(item)
            if h in missing:
                reason = "missing_alignment"
            elif h in blocked:
                reason = "no_speech_phones"
            elif d["clip"]:
                continue
            else:
                reason = d["reason"]
            text, secs = (
                ir.receipts[c]
                .execute(
                    """select u.text,j.seconds from jobs j join units u on j.unit=u.id
             where j.id=? and j.sha=? and j.voice=? and j.state='accepted'""",
                    (j, h, page[2]),
                )
                .fetchone()
            )
            expected = [
                w.get("text")
                for w in row["words"]
                if item["tokens"][0]
                <= w["tokens"][0]
                < w["tokens"][1]
                <= item["tokens"][1]
            ]
            result[reason].append(
                {
                    "reason": reason,
                    "text": text,
                    "secs": secs,
                    "target": item.get("text", text),
                    "voice": page[2],
                    "page": page,
                    "par": patch["par"],
                    "tokens": item["tokens"],
                    "mode": d["mode"],
                    "expected": expected,
                    "sha": h,
                    "campaign": c,
                    "job": j,
                }
            )
    p.require(
        {k: len(v) for k, v in result.items()}
        == json.loads((replay.OUT / "report.json").read_bytes())["remaining"],
        "hold cohort changed",
    )
    return result


GUIDE = {
    "weak_neighbor": (
        "Weak speech near a pause",
        "Listen for a faint ending or a soft attack. The gap was long enough, but one side had too little speech energy to confirm a safe cut.",
    ),
    "competing_pauses": (
        "Competing pauses",
        "Listen for two possible breaks. A hesitation inside a word or phrase can look like a sentence ending.",
    ),
    "no_clear_pause": (
        "No clear pause",
        "Does the voice run straight into the next sentence? The detector found no qualifying quiet gap near the expected transition.",
    ),
    "short_pause": (
        "Short pause",
        "A gap was detected, but it left less than 40 ms of quiet on each side of a midpoint cut. Listen for a natural but very fast transition.",
    ),
    "compressed_alignment": (
        "Compressed word",
        "Listen for the marked word. It may be spoken very quickly, blended, omitted, or simply timed incorrectly by MFA.",
    ),
    "highlight_timing": (
        "Highlight timing",
        "The processed cues crowd a word or a clip edge. Listen for intelligible speech while watching whether the moving highlight keeps up.",
    ),
    "token_mismatch": (
        "Text and audio mapping",
        "Compare the transcript with what you hear. The reader could not match its tokens to the recording one for one.",
    ),
    "ambiguous_text": (
        "Repeated text",
        "The selected phrase occurs more than once. Listen to each highlighted occurrence. They may both sound right even though the reader cannot choose a unique cut.",
    ),
    "no_speech_phones": (
        "No speech sounds identified",
        "MFA found no non-silence phones. Can you hear recognizable speech? A name or interjection can defeat the model even when the recording is clear.",
    ),
    "missing_alignment": (
        "Missing alignment",
        "MFA returned no usable word intervals. Listen for missing, repeated or unclear speech. The entire recording is marked because there is no reliable time for a narrower highlight.",
    ),
}


def locate_issue(d, x, marks):
    reason = d["reason"]
    text = d["text"]
    words = list(p.align.pattern.finditer(text))
    if reason in ("no_speech_phones", "missing_alignment"):
        note = (
            "No reliable word timing. This master covers all three held requests."
            if reason == "missing_alignment"
            else "Whole take marked. Word timing is unavailable."
        )
        return x, [], [(0, len(words))], note
    p.require(len(words) == len(marks), "word count")
    y, starts = p.process(x, [0] + [m[0] for m in marks[1:]])
    target = d["target"]
    if reason == "ambiguous_text":
        hits = []
        for k, m in enumerate(words):
            if text.startswith(target, m.start()):
                hits.append((k, k + len(p.align.pattern.findall(target))))
        if len(hits) < 2:
            return None
        return y, starts, hits, f"Every possible match for “{target}” is marked."
    span = p.locate(text, target)
    if not span:
        return None
    i, j = span
    if reason == "token_mismatch":
        a = [m.group() for m in words[i:j]]
        b = d["expected"]
        k = next((k for k, (s, t) in enumerate(zip(a, b)) if s != t), None)
        if k is None:
            return None
        end = min(j, i + k + (2 if b[k] is None else 1))
        note = (
            f"The transcript has “{a[k]}” where the reader expects “{b[k]}”."
            if b[k]
            else "The reader has no single word match at this position."
        )
        return y, starts, [(i + k, end)], note
    if reason == "compressed_alignment":
        idx = min(
            range(max(0, i - 1), min(len(words), j + 1)),
            key=lambda k: marks[k][1] - marks[k][0],
        )
        ms = round(1000 * (marks[idx][1] - marks[idx][0]))
        p.require(ms < 40, "duration changed")
        return (
            y,
            starts,
            [(idx, idx + 1)],
            f"MFA assigned “{words[idx].group()}” just {ms} ms. The screening threshold is 40 ms.",
        )
    evidence = p.measure(x, marks, span)
    points = evidence["points"]
    if reason == "highlight_timing":
        a = evidence["edges"][str(i)]["sample"] if i else 0
        b = evidence["edges"][str(j)]["sample"] if j < len(words) else len(y)
        pts = [a] + points[i + 1 : j] + [b]
        k = min(range(j - i), key=lambda z: pts[z + 1] - pts[z])
        gap = round((pts[k + 1] - pts[k]) * 1000 / RATE)
        if gap < 40:
            return (
                y,
                starts,
                [(i + k, i + k + 1)],
                f"The proposed cut gives “{words[i + k].group()}” a {gap} ms highlight window.",
            )
        k = i if i and a <= points[i - 1] else j
        if not 0 < k < len(words):
            return None
        return (
            y,
            starts,
            [(k - 1, k + 1)],
            "The proposed cut conflicts with an adjacent word onset.",
        )
    hits = []
    notes = []
    for k in span:
        if evidence["edges"].get(str(k), {}).get("hold") != reason:
            continue
        hits.append((k - 1, k + 1))
        notes.append(f"“{words[k - 1].group()}” → “{words[k].group()}”")
    p.require(hits, "boundary changed")
    return y, starts, hits, "Listen across " + ", ".join(notes) + "."


def prepare(d):
    h = d["sha"]
    path = p.review.stores[d["campaign"]] / h[:2] / h[2:4] / (h + ".flac")
    p.require(p.digest(path.read_bytes()) == h, "master drift")
    x, s = p.sf.read(path)
    p.require(s == RATE and x.ndim == 1, "audio format")
    record = p.provider.get(h, d["voice"], d["text"])
    result = locate_issue(d, x, record[0] if record else None)
    if not result:
        return None
    y, starts, hits, note = result
    duration = len(y) / s
    times = [*starts, duration]
    ranges = [(times[a], times[b]) for a, b in hits] if starts else [(0, duration)]
    buf = io.BytesIO()
    p.sf.write(buf, y, s, format="WAV", subtype="PCM_16")
    return (
        dict(d, starts=starts, hits=hits, ranges=ranges, note=note, duration=duration),
        y,
        buf.getvalue(),
    )


def samples(groups):
    seen = set()
    for reason in GUIDE:
        found = []
        pool = groups[reason]
        for sex in ("f", "m"):

            def rank(d, sex=sex):
                return (
                    d["voice"][4] != sex,
                    abs(d["secs"] - 6),
                    d["sha"],
                    d["tokens"],
                )

            for d in sorted(pool, key=rank):
                if d["sha"] in seen or d["text"] in found:
                    continue
                item = prepare(d)
                if item:
                    seen.add(d["sha"])
                    found.append(d["text"])
                    yield item
                    break
        p.require(found, "no sample for " + reason)


def transcript(d):
    text = d["text"]
    out = []
    last = 0
    for i, m in enumerate(p.align.pattern.finditer(text)):
        out.append(escape(text[last : m.start()]))
        hot = any(a <= i < b for a, b in d["hits"])
        tag = "mark" if hot else "span"
        cue = f' data-t="{d["starts"][i]}"' if d["starts"] else ""
        out.append(f"<{tag}{cue}>{escape(m.group())}</{tag}>")
        last = m.end()
    return "".join(out) + escape(text[last:])


def waveform(d, y):
    peaks = np.array([np.max(abs(s)) for s in np.array_split(y, 400)])
    peaks = np.sqrt(peaks / peaks.max()) * 32
    svg = ['<svg viewBox="0 0 1000 80" preserveAspectRatio="none" aria-hidden="true">']
    for a, b in d["ranges"]:
        pos = 1000 * a / d["duration"]
        svg.append(
            f'<rect x="{pos:.2f}" width="{max(4, 1000 * (b - a) / d["duration"]):.2f}" height="80" fill="#ffe1a2"/>'
        )
    for i, h in enumerate(peaks):
        t = (i + 0.5) * d["duration"] / 400
        ink = "#ac490b" if any(a <= t < b for a, b in d["ranges"]) else "#47726d"
        svg.append(
            f'<path stroke="{ink}" stroke-width="1.8" d="M{i * 2.5 + 1} {40 - h:.1f}v{max(1, 2 * h):.1f}"/>'
        )
    return "".join(svg) + "</svg>"


def card(d, y, wav, n):
    audio = base64.b64encode(wav).decode()
    book, _, voice, page = d["page"]
    title = book.replace("-", " ").title()
    times = (
        " · ".join(f"{a:.2f}–{b:.2f} s" for a, b in d["ranges"])
        if d["starts"]
        else "Full recording"
    )
    ranges = escape(json.dumps(d["ranges"]))
    return f'''<article data-ranges="{ranges}" id="take-{n}">
    <header><strong>{escape(title)} · p. {page}</strong><small>{voice}　/　{d["mode"].upper()}</small></header>
    <p lang="it">{transcript(d)}</p>
    <div class="hint">{escape(d["note"])}</div>
    <div class="wave">{waveform(d, y)}<i></i></div>
    <div class="scale"><span>0:00</span><b>{times}</b><span>{d["duration"]:.2f} s</span></div>
    <audio controls preload="metadata" src="data:audio/wav;base64,{audio}"></audio>
    <div class="actions"><button class="focus">▶　Play focus</button><button class="loop" aria-pressed="false">Loop focus</button><button class="full">From start</button></div>
    <output role="status"></output>
    <details><summary>Recording details</summary>{escape(d["reason"])} · {d["campaign"]} job {d["job"]} · paragraph index {d["par"]} · tokens [{d["tokens"][0]}, {d["tokens"][1]})<br>Selected text · <span lang="it">{escape(d["target"])}</span><br>Master SHA-256 · {d["sha"]}</details>
    </article>'''


def main():
    import os
    import re

    os.umask(0o077)
    OUT.mkdir(parents=True, exist_ok=True)
    groups = cases()
    chosen = list(samples(groups))
    nav = []
    body = []
    for i, (key, (title, tip)) in enumerate(GUIDE.items(), 1):
        label = f"<em>{i:02}</em> {escape(title)}"
        nav.append(f'<a href="#{key}">{label}</a>')
        body.append(
            f'<section id="{key}"><h2>{label}</h2><div class="tip">{escape(tip)}</div>'
        )
        for n, (d, y, wav) in enumerate(chosen, 1):
            if d["reason"] == key:
                body.append(card(d, y, wav, n))
        body.append("</section>")
    template = Path(__file__).with_name("hold_listen.html").read_text()
    html = (
        template.replace("@@NAV@@", "".join(nav))
        .replace("@@BODY@@", "".join(body))
        .replace("@@N@@", str(len(chosen)))
    )
    page = OUT / "index.html"
    page.write_text(html)
    encoded = re.findall(r'src="data:audio/wav;base64,([^"]+)"', page.read_text())
    for src, (d, y, wav) in zip(encoded, chosen, strict=True):
        p.require(base64.b64decode(src, validate=True) == wav, "embedded WAV mismatch")
        decoded, rate = p.sf.read(io.BytesIO(wav))
        p.require(
            rate == RATE
            and len(decoded) == len(y)
            and np.max(abs(y - decoded)) <= 1 / 32768 + 1e-7,
            "PCM mismatch",
        )
    (OUT / "samples.json").write_text(
        json.dumps([d for d, _, _ in chosen], ensure_ascii=False, indent=2)
    )
    print(page, len(chosen), page.stat().st_size)


if __name__ == "__main__":
    main()
