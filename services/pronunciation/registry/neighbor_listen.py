"""Build a private, standalone audit of the 30 legacy sentence neighbor flags."""

import base64
import io
import json
import os
import re
import sqlite3
from html import escape
from pathlib import Path

import numpy as np

import process_selection as p

OUT = p.HOME / "neighbor-listening"
HERE = Path(__file__).parent


def readonly(path):
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=30)


def records():
    cache = readonly(p.OUT / "cache.db")
    provider = object.__new__(p.mfa_provider.Provider)
    provider.db = readonly(p.OUT / "mfa345.db")
    rows = list(p.query((HERE / "neighbor_listen.sql").read_text()))
    p.require(len(rows) == 30, "cohort changed")
    for num, (recipe, manifest, ds, r) in enumerate(rows, 1):
        p.recipe = recipe
        s = r["sentences"]
        (flag,) = [i for i, d in enumerate(ds) if d[3] == "mfa_neighbor"]
        ref = p.candidate(s[flag])
        campaign, job, h = ref
        db = readonly(p.HOME / (campaign + ".db"))
        store = Path(
            db.execute("select value from meta where key='store'").fetchone()[0]
        )
        v = r["voice"]
        (text,) = db.execute(
            "select u.text from jobs j join units u on j.unit=u.id where j.id=? and j.sha=? and j.voice=? and j.state='accepted'",
            (job, h, v),
        ).fetchone()
        record = provider.get(h, v, text)
        cuts = []
        for i, item in enumerate(s):
            if p.candidate(item) != ref:
                continue
            trial = dict(item, timeline=p.MFA, alignment_key=p.catalog.key(*record))
            trial.pop("processed_range", None)
            trial.pop("word_starts", None)
            key = p.cache_key(ref, r["location"][2], text, trial, True)
            clip = json.loads(
                cache.execute("select body from clip where id=?", (key,)).fetchone()[0]
            )
            cuts.append((i, clip))
        (((l, left), (k, right)),) = [
            (a, b)
            for a, b in zip(cuts, cuts[1:])
            if a[1]["bounds"][1] != b[1]["bounds"][0]
        ]
        a, b = left["bounds"][1], right["bounds"][0]
        p.require(k == l + 2 and a < b, "unexpected join")
        x = text.index(s[l]["text"]) + len(s[l]["text"])
        z = text.index(s[k]["text"])
        mid = text[x:z].strip()
        p.require(
            "".join(mid.split()) == "".join(s[l + 1]["text"].split()), "middle mismatch"
        )
        src = store / h[:2] / h[2:4] / (h + ".flac")
        p.require(p.digest(src.read_bytes()) == h, "source drift")
        pcm, sr = p.sf.read(src)
        p.require(sr == p.RATE, "sample rate")
        marks = record[0]
        y, _ = p.process(pcm, [0] + [m[0] for m in marks[1:]])
        for idx, c in ((l, left), (k, right)):
            span = p.locate(text, s[idx]["text"])
            ev = p.measure(pcm, marks, span)
            bounds = [
                0
                if j == 0
                else len(y)
                if j == len(marks)
                else ev["edges"][str(j)]["sample"]
                for j in span
            ]
            p.require(bounds == c["bounds"] and c["master"] == h, "bounds drift")
        yield (
            dict(
                num=num,
                manifest=manifest,
                location=r["location"],
                voice=v,
                master=h,
                flag=flag + 1,
                first=l + 1,
                second=k + 1,
                before=s[l]["text"],
                mid=mid,
                after=s[k]["text"],
                middle_state=ds[l + 1][3],
                reader=s[l + 1]["text"],
                left=left,
                right=right,
                seconds=len(y) / sr,
            ),
            y,
        )


def rendered(c):
    import subprocess

    h = c["sha"]
    src = p.OUT / "media" / h[:2] / (h + ".m4a")
    p.require(p.digest(src.read_bytes()) == h, "clip drift")
    pcm = subprocess.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-",
        ]
    )
    x = np.frombuffer(pcm, dtype="<i2")
    p.require(0 <= len(x) - c["samples"] < 1024, "clip duration")
    return x[: c["samples"]]


def player(x, title):
    f = io.BytesIO()
    if x.dtype != np.int16:
        x = np.clip(np.rint(x * 32768), -32768, 32767).astype("int16")
    p.sf.write(f, x, p.RATE, format="WAV", subtype="PCM_16")
    f.seek(0)
    decoded, sr = p.sf.read(f, dtype="int16")
    p.require(sr == p.RATE and np.array_equal(decoded, x), "PCM mismatch")
    wav = f.getvalue()
    return f'<audio controls preload="metadata" src="data:audio/wav;base64,{base64.b64encode(wav).decode()}" aria-label="{title}" data-hash="{p.digest(wav)}"></audio>'


def card(d, y):
    n = d["num"]
    book, page, lang, par = d["location"]
    a, b = d["left"]["bounds"][1], d["right"]["bounds"][0]
    start, end = a / p.RATE, b / p.RATE
    peaks = np.array([np.max(abs(w)) for w in np.array_split(y, 540)])
    heights = 2 + 82 * (peaks / peaks.max()) ** 0.65
    bars = "".join(
        f'<rect x="{2 * j}" y="{50 - v / 2:.1f}" width="1.45" height="{v:.1f}" />'
        for j, v in enumerate(heights)
    )
    u, v = a / len(y) * 100, b / len(y) * 100
    note = (
        "Separate take available"
        if d["middle_state"] == "whole"
        else "Separate take still needed"
    )
    tiles = ""
    for title, x in [
        ("Left cut", rendered(d["left"])),
        ("Middle only", y[a:b]),
        ("Right cut", rendered(d["right"])),
    ]:
        tiles += f"<div><strong>{title}</strong>{player(x, title)}</div>"
    return f'''<article id="case-{n}" data-start="{start}" data-end="{end}" data-lang="{lang}">
<header><b>{n:02} / 30</b> {escape(book.replace("-", " ").title())} · p. {page} <code>{d["voice"]}</code></header>
<p lang="{lang}">{escape(d["before"])} <mark>{escape(d["mid"])}</mark> {escape(d["after"])}</p>
<div class="caption">{note} · {end - start:.3f} s between cuts</div>
<div class="wave"><div class="band" style="left:{u}%;width:{v - u}%"></div><svg viewBox="0 0 1080 100" preserveAspectRatio="none">{bars}</svg><i></i></div>
<div class="times"><span>0 s</span><b>{start:.3f} → {end:.3f} s</b><span>{len(y) / p.RATE:.2f} s</span></div>
<div class="actions"><button class="focus">▶ Hear both edges</button><button class="loop">Loop edges</button><button class="full">From start</button></div>
{player(y, "Full recording")}
<section>{tiles}</section>
<details><summary>Recording details</summary>Paragraph {par + 1} · Compared sentences {d["first"]} and {d["second"]} · Database flag on sentence {d["flag"]}<br>Middle reader text · {escape(d["reader"])}<br>Sample boundaries at 24 kHz · {a:,} and {b:,}<br>Master · {d["master"]}</details></article>'''


def build():
    os.umask(0o077)
    OUT.mkdir(exist_ok=True)
    snapshot = OUT / "cases.json"
    cards = []
    data = []
    for d, y in records():
        cards.append(card(d, y))
        data.append(d)
    if snapshot.exists():
        p.require(json.loads(snapshot.read_bytes()) == data, "snapshot changed")
    snapshot.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    html = (
        Path(__file__)
        .with_suffix(".html")
        .read_text()
        .replace("<!--cards-->", "".join(cards))
    )
    page = OUT / "listen.html"
    page.write_text(html)
    clips = re.findall(
        r'base64,([^"]+)" aria-label="[^"]+" data-hash="([^"]+)"', page.read_text()
    )
    p.require(
        len(clips) == 120
        and all(p.digest(base64.b64decode(x, validate=True)) == h for x, h in clips),
        "embedded bytes",
    )
    print(page, page.stat().st_size)


if __name__ == "__main__":
    build()
