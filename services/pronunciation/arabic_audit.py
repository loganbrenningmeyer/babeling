"""Read-only SILMA queue audit. Export local playback and measurement files."""

import argparse
import csv
import io
import json
import random
import re
import sqlite3
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

from arabic_policy import OMAR, STUDIO
from fleet import clip, digest


def normalize(text):
    return "".join(
        c for c in unicodedata.normalize("NFC", text) if c.isalnum()
    ).translate(str.maketrans("أإآى", "اااي"))


def edits(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a):
        w = [i + 1]
        for j, y in enumerate(b):
            w.append(min(w[-1] + 1, d[j + 1] + 1, d[j] + (x != y)))
        d = w
    return d[-1]


def repeated_audio(x):
    """Detect copied voiced PCM even when both decoders collapse a loop."""
    width = 12000  # half a second at 24 kHz
    pcm = (x * 32768).astype("int16").tobytes()
    for start in range(0, len(x) - 2 * width + 1, width // 2):
        if np.mean(x[start : start + width] ** 2) < 1e-5:
            continue
        end = (start + width) * 2
        if pcm.find(pcm[start * 2 : end], end) >= 0:
            return True
    return False


def audio_features(raw):
    x, sr = sf.read(io.BytesIO(raw), dtype="float32")
    if x.ndim != 1 or sr != 24000 or len(x) < 480:
        raise ValueError("Invalid waveform")
    p = np.mean(x[-(len(x) // 240) * 240 :].reshape(-1, 240) ** 2, axis=1)
    active = np.flatnonzero(p > p.max() * 0.001)
    if not len(active):
        raise ValueError("Silent accepted clip")
    return {
        "loop": bool(repeated_audio(x)),
        "span_ms": int(active[-1] - active[0] + 1) * 10,
        "gap_ms": int(max(np.diff(active), default=1) - 1) * 10,
        "tail_ms": int(len(p) - 1 - active[-1]) * 10,
        "end_db": round(float(10 * np.log10(max(p[-2:].mean(), 1e-10))), 1),
    }


def inspect(folder, out, *, direct=False):
    out.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(
        (folder.resolve() / "queue.db").as_uri() + "?mode=ro", uri=True
    )
    db.row_factory = sqlite3.Row
    meta = dict(db.execute("select * from meta"))
    store = Path(meta["store"])
    forms = json.loads(meta.get("numeric_forms", "{}"))

    def read(file):
        return json.loads((out / file).read_text()) if (out / file).is_file() else {}

    transcripts = read("asr.json")
    notes = read("notes.json")
    rows = []
    picks = {}
    for rec in db.execute("""select j.id,j.unit,j.voice,j.state,j.reason,j.attempt,j.seconds,j.sha,j.kind,j.size,u.text
                          from jobs j join units u on j.unit=u.id order by j.id"""):
        x = dict(rec)
        x["name"] = {STUDIO: "Studio", OMAR: "Omar"}[x["voice"]]
        if x["kind"] == "word":
            x["group"] = "Short words" if x["size"] <= 5 else "Longer words"
        else:
            x["group"] = "Short passages" if x["size"] <= 60 else "Long passages"
        x["notes"] = notes.get(str(x["id"]), "")
        alerts = []
        if "local_retake:" + str(x["id"]) in meta:
            alerts.append("Local retake after quarantine")
        x["spoken"] = forms.get(x["kind"] + "|" + x["text"], x["text"])
        if any(c.isdigit() for c in x["text"]):
            alerts.append("Check numeric reading")
        if x["state"] == "accepted":
            h = x["sha"]
            raw = clip(store, h).read_bytes()
            if digest(raw) != h:
                raise ValueError(f"Damaged clip {x['id']}")
            x.update(audio_features(raw))
            if x["loop"]:
                alerts.append("Repeated audio")
            if x["end_db"] >= -35:
                alerts.append("Near boundary")
            if x["gap_ms"] >= 750:
                alerts.append("Pause")
            if x["tail_ms"] > 850:
                alerts.append("Trailing silence")
            if x["kind"] == "word":
                t = x["spoken"]
                coeff = (
                    [180, 70, 39, 57, -12]
                    if x["voice"] == STUDIO
                    else [212, 61, 33, 44, -16]
                )
                # Exploratory fit from the local validation. Never reject on this alone.
                features = [1] + [
                    len(re.findall(p, t)) for p in ("[ء-ي]", "[َُِ]", "[ًٌٍّ]", "[اوىيآ]")
                ]
                x["expected_ms"] = int(np.dot(coeff, features))
                if not 0.7 <= x["span_ms"] / x["expected_ms"] <= 1.35:
                    alerts.append("Check pace")
                if not re.search("[ء-ي]", t):
                    alerts.append("Number or foreign text")
            elif h in transcripts:
                x["heard"] = transcripts[h][0]
                a, b = normalize(x["spoken"]), normalize(x["heard"])
                x["edits"] = edits(a, b)
                x["letters"] = len(a)
                if (
                    not b
                    or len(b) < len(a) * 0.72
                    or x["edits"] > max(2, len(a) * 0.18)
                ):
                    alerts.append("Transcript")
                words = [normalize(w) for w in x["spoken"].split() if normalize(w)]
                if (
                    words
                    and len(words[0]) >= 2
                    and words[0] not in b[: len(words[0]) + 2]
                ):
                    alerts.append("Opening")
                if words and not b.endswith(words[-1]):
                    alerts.append("Ending")
                if any(m[0] not in a for m in re.finditer(r"(.{4,}?)\1", b)):
                    alerts.append("Possible repeat")
            x["path"] = str(clip(Path("clips"), h))
            local = out / x["path"]
            if direct:
                x["path"] = str(clip(store, h).resolve())
            elif local.resolve() != clip(store, h).resolve():
                local.parent.mkdir(parents=True, exist_ok=True)
                local.write_bytes(raw)
            picks.setdefault((x["name"], x["group"]), []).append(x)
        x["review"] = ", ".join(alerts)
        x["sample"] = False
        rows.append(x)
    db.close()
    rng = random.Random(2907)
    for group in picks.values():
        for x in rng.sample(group, min(len(group), 5)):
            x["sample"] = True
    if direct:
        return rows
    with (out / "results.csv").open("w") as f:
        w = csv.DictWriter(
            f, fieldnames=list(dict.fromkeys(k for x in rows for k in x))
        )
        w.writeheader()
        w.writerows(rows)
    (out / "data.js").write_text("const rows=" + json.dumps(rows, ensure_ascii=False))
    (out / "index.html").write_bytes(
        Path(__file__).with_name("arabic_audit.html").read_bytes()
    )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    result = inspect(args.folder, args.out)
    print(sum(x["state"] == "accepted" for x in result), "accepted of", len(result))
