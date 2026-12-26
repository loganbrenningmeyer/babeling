"""Build a private standalone listening test from the actual registry outputs."""

import base64
import io
import json
import sqlite3
import subprocess
import wave
from pathlib import Path
from types import SimpleNamespace

from catalog import HERE, ROOT, default  # isort: skip
from api.services.catalog_spelling import pane_digest
from build import pane
from prepare import digest

out = ROOT / "outputs/audio-registry"
audio = {}
pages = []


def decoded_wav(path, samples, rate):
    # Audition the actual AAC encode, including compression artifacts. Some
    # embedded browsers can play PCM but have no native AAC decoder.
    pcm = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            str(rate),
            "-f",
            "s16le",
            "pipe:1",
        ]
    )
    if len(pcm) < samples * 2:
        raise ValueError(f"Truncated AAC recording: {path}")
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "NONE"))
        wav.writeframes(pcm[: samples * 2])
    return output.getvalue()


def add(path, sha, mime, *, samples=None, rate=None):
    if sha not in audio:
        raw = path.read_bytes()
        if digest(raw) != sha:
            raise ValueError(f"Checksum mismatch for {path}")
        if mime == "wav":
            raw = decoded_wav(path, samples, rate)
        audio[sha] = f"data:audio/{mime};base64," + base64.b64encode(raw).decode()


def collect(report, store):
    args = SimpleNamespace(run=default, book=report["book"], page=report["page"])
    p, pin = pane(args, report["lang"])
    if pane_digest(p) != report["pane"] or pin["build"] != report["build"]:
        raise ValueError("Review belongs to a different edition")
    for asset in report["assets"].values():
        media = asset["media"]
        if not media:
            continue
        master = asset["master"]
        add(store / master[:2] / master[2:4] / (master + ".flac"), master, "flac")
        for clip in [media["full"], *media["sentences"]]:
            if clip:
                sha = clip["sha"]
                add(
                    out / "media" / sha[:2] / (sha + ".m4a"),
                    sha,
                    "wav",
                    samples=clip["samples"],
                    rate=report["rate"],
                )
    for span in report["spans"]:
        lo, hi = span["tokens"]
        span["text"] = "".join(p["words"][i] + p["spaces"][i] for i in range(lo, hi))
        span["cuts"] = [0]
        for index in span["breaks"]:
            token = span["words"][index]["tokens"][0]
            while token > lo and p["sentIds"][token - 1] == p["sentIds"][token]:
                token -= 1
            span["cuts"].append(
                sum(len(p["words"][i]) + len(p["spaces"][i]) for i in range(lo, token))
            )
        span["cuts"].append(len(span["text"]))
    pages.append(report)


if __name__ == "__main__":
    db = sqlite3.connect((default / "queue.db").as_uri() + "?mode=ro", uri=True)
    store = Path(db.execute("SELECT value FROM meta WHERE key='store'").fetchone()[0])
    db.close()
    paths = sorted(
        (out / "review").glob("*/*/*.json"),
        key=lambda p: (
            p.parts[-3] != "pinocchio",
            p.parts[-3],
            p.parts[-2],
            int(p.stem),
        ),
    )
    if not paths:
        raise SystemExit("Build a review page first")
    for path in paths:
        collect(json.loads(path.read_text()), store)
    data = json.dumps(
        {"pages": pages, "audio": audio}, ensure_ascii=False, separators=(",", ":")
    )
    template = (HERE / "review.html").read_text()
    dest = out / "listen.html"
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(template.replace("REVIEW_DATA", data.replace("<", "\\u003c")))
    tmp.replace(dest)
    print(dest)
