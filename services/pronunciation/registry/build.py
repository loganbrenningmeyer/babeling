"""Produce immutable media and review manifests. Never mutate fleet state."""

import gzip
import json
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import align_words
import level
import numpy as np
import soundfile as sf
from api.services.catalog_spelling import pane_digest, project
from catalog import HERE, key
from prepare import digest, verified

RATE = 24000
BITRATE = "64k"


def boundary(x, starts, index):
    """Find a quiet interval near the estimated onset. Ambiguous cuts require review."""
    mark = starts[index]
    lo = max(mark - 0.32, starts[index - 1] + 0.045)
    hi = min(
        mark + 0.14,
        (starts[index + 1] if index + 1 < len(starts) else len(x) / RATE) - 0.045,
    )
    step = RATE // 200
    samples = x[round(lo * RATE) : round(hi * RATE)]
    blocks = samples[: len(samples) // step * step].reshape(-1, step)
    quiet = np.mean(blocks**2, axis=1) < 10 ** (-45 / 10)
    gaps = [(a, b) for a, b in level.runs(quiet) if b - a >= 10]
    if len(gaps) != 1:
        return None
    a, b = gaps[0]
    return int(round(lo * RATE) + (a + b) * step // 2)


FAST_AAC = False


def aac_roundtrip(path, samples):
    """Use FFmpeg in process, including a full decode of the finished file."""
    import av

    with av.open(str(path), "w", format="mp4", options={"movflags": "+faststart"}) as out:
        stream = out.add_stream("aac", rate=RATE)
        stream.layout = "mono"
        stream.bit_rate = 64000
        frame = av.AudioFrame.from_ndarray(samples.astype("float32")[None, :],
                                          format="fltp", layout="mono")
        frame.sample_rate = RATE
        frame.pts = 0
        out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    with av.open(str(path)) as src:
        frames = [f.to_ndarray().ravel() for f in src.decode(audio=0)]
    if not frames:
        raise ValueError("Empty decoded AAC")
    return np.concatenate(frames)


def encode(out, x, starts):
    if len(x) < RATE * 0.08 or not np.isfinite(x).all() or np.max(abs(x)) < 0.001:
        raise ValueError("Invalid speech signal")
    with TemporaryDirectory(dir=out) as folder:
        tmp = Path(folder) / "clip.m4a"
        if FAST_AAC:
            decoded = aac_roundtrip(tmp, x)
        else:
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "f32le",
                    "-ar",
                    str(RATE),
                    "-ac",
                    "1",
                    "-i",
                    "pipe:0",
                    "-c:a",
                    "aac",
                    "-b:a",
                    BITRATE,
                    "-movflags",
                    "+faststart",
                    str(tmp),
                ],
                input=x.astype("<f4").tobytes(),
                check=True,
            )
            decoded = np.frombuffer(
                subprocess.check_output(
                    ["ffmpeg", "-v", "error", "-i", str(tmp), "-f", "f32le", "pipe:1"]
                ),
                dtype="<f4",
            )
        if (
            not len(x) - 24 <= len(decoded) <= len(x) + 1024
            or not np.isfinite(decoded).all()
            or np.max(abs(decoded)) < 0.001
        ):
            raise ValueError("Decoded AAC failed duration or signal check")
        points = [int(i) for i in starts]
        end = min(len(x), len(decoded))
        if (
            not points
            or points[0] != 0
            or any(a >= b for a, b in zip(points, points[1:] + [end]))
        ):
            raise ValueError("Cue outside delivery timeline")
        sha = digest(tmp.read_bytes())
        dst = out / "media" / sha[:2] / (sha + ".m4a")
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp.replace(dst)
        return {"sha": sha, "samples": end, "starts": points}


def render(out, path, lang, text, breaks):
    x, rate = sf.read(path)
    if rate != RATE or x.ndim != 1:
        raise ValueError("Unexpected master format")
    starts = align_words.times(path, lang, text)
    if not starts:
        raise ValueError("Missing word marks")
    y, starts = level.process(x, rate, starts, level.OPTIONS)
    points = [round(t * rate) for t in starts]
    result = {"full": encode(out, y, points), "sentences": []}
    if breaks:
        edges = [0] + [boundary(y, starts, i) for i in breaks] + [len(y)]
        for a, b, i, j in zip(edges, edges[1:], [0] + breaks, breaks + [len(points)]):
            if (
                a is None
                or b is None
                or b - a < 0.08 * RATE
                or b <= points[j - 1]
                or (i and a <= points[i - 1])
            ):
                result["sentences"].append(None)
            else:
                result["sentences"].append(
                    encode(out, y[a:b], [0] + [p - a for p in points[i + 1 : j]])
                )
    return result


def materialize(db, out, store, row, recipe, breaks, stats):
    job, lang, text, master, size = row
    path = store / master[:2] / master[2:4] / (master + ".flac")
    version = key(recipe, lang, text, breaks)
    try:
        if path.stat().st_size != size or digest(path.read_bytes()) != master:
            raise ValueError("Master checksum mismatch")
        hit = db.execute(
            "SELECT metadata FROM build WHERE master=? AND recipe=?", (master, version)
        ).fetchone()
        if hit and hit[0]:
            data = json.loads(hit[0])
            hashes = [c["sha"] for c in [data["full"], *data["sentences"]] if c]
            if all(
                p.is_file() and digest(p.read_bytes()) == sha
                for sha in hashes
                for p in [out / "media" / sha[:2] / (sha + ".m4a")]
            ):
                stats["reused"] += 1
                return data
        data = render(out, path, lang, text, breaks)
        with db:
            db.execute(
                "INSERT OR REPLACE INTO build VALUES(?,?,?,NULL)",
                (master, version, json.dumps(data)),
            )
        stats["encoded"] += 1
        return data
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        with db:
            db.execute(
                "INSERT OR REPLACE INTO build VALUES(?,?,NULL,?)",
                (master, version, str(exc)),
            )
        stats["failed"] += 1
        print("Failed job", job, exc)
        return None


def pane(args, lang):
    release = json.loads((args.run / "published.json").read_text())[args.book]
    number = str(args.page)
    if args.page in release["view"]["skip"]:
        raise ValueError("Hidden page")
    meta = json.loads(verified(release["pin"]))["pages"][number]
    pairs = json.loads(gzip.decompress(verified(meta)))["alignments"]
    pair = next(k for k, v in pairs.items() if lang in k.split("-") and v)
    side = "src" if pair.startswith(lang) else "tgt"
    p = pairs[pair][side]
    if lang == release["lang"] and number in release["edits"]:
        check, edits = release["edits"][number]
        if pane_digest(p) != check:
            raise ValueError("Spelling mismatch")
        p = project(pairs[pair], side, edits)[side]
        if len(p.get("originalWords", {})) != len(edits):
            raise ValueError("Spelling projection failed")
    return p, release["pin"]


def page(args, src, db, run):
    out = args.output
    store = args.store or Path(
        src.execute("select value from meta where key='store'").fetchone()[0]
    )
    (lang,) = src.execute(
        "select lang from units u join jobs j on j.unit=u.id where voice=? limit 1",
        (args.voice,),
    ).fetchone()
    p, pin = pane(args, lang)
    recipe = key(
        "v1",
        BITRATE,
        digest(align_words.MODEL.read_bytes()),
        *[
            digest((HERE / name).read_bytes())
            for name in ("build.py", "level.py", "align_words.py")
        ],
        subprocess.check_output(["ffmpeg", "-version"]).decode(),
    )
    report = {
        "run": run,
        "book": args.book,
        "page": args.page,
        "lang": lang,
        "voice": args.voice,
        "rate": RATE,
        "recipe": recipe,
        "edition": pin["release"],
        "build": pin["build"],
        "pane": pane_digest(p),
        "status": "review",
        "spans": [],
        "assets": {},
    }
    work = {}
    amp = {"es": "y", "fr": "et", "en": "and", "de": "und", "it": "e"}[lang]

    def register(unit, breaks):
        row = src.execute(
            """SELECT j.id,u.lang,u.text,j.sha,j.bytes FROM jobs j JOIN units u ON j.unit=u.id
            WHERE j.unit=? AND j.voice=? AND j.state='accepted'""",
            (unit, args.voice),
        ).fetchone()
        if not row:
            return None
        take = db.execute(
            "SELECT lookup FROM take WHERE run=? AND job=? AND master=? AND live=1",
            (run, row[0], row[3]),
        ).fetchone()
        if not take:
            return None
        asset = key(take[0], row[3], breaks)
        work[asset] = (row, breaks)
        return asset

    rows = src.execute(
        """SELECT lo,hi,sent,unit,text FROM spans s JOIN units u ON s.unit=u.id
        WHERE book=? AND page=? AND s.lang=? ORDER BY lo""",
        (args.book, args.page, lang),
    )
    for lo, hi, sent, unit, text in rows:
        pieces = [p["words"][i] + p["spaces"][i] for i in range(lo, hi)]
        raw = "".join(pieces)
        if (
            raw.strip().replace("&", amp) != text
            or json.loads(sent) != p["sentIds"][lo:hi]
        ):
            raise ValueError("Queue and visible text differ")
        offsets = [i for i, part in enumerate(pieces, lo) for _ in part]
        words = []
        for m in align_words.pattern.finditer(raw):
            start = offsets[m.start()]
            word = m[0].replace("&", amp)
            uid = src.execute(
                "SELECT id FROM units WHERE lang=? AND kind='word' AND text=?",
                (lang, word),
            ).fetchone()
            words.append(
                {
                    "tokens": [start, offsets[m.end() - 1] + 1],
                    "chars": list(m.span()),
                    "sentence": p["sentIds"][start],
                    "audio": register(uid[0], []) if uid else None,
                }
            )
        breaks = [
            i
            for i in range(1, len(words))
            if words[i]["sentence"] != words[i - 1]["sentence"]
        ]
        report["spans"].append(
            {
                "tokens": [lo, hi],
                "paragraph": p["parIds"][lo],
                "words": words,
                "breaks": breaks,
                "audio": register(unit, breaks),
            }
        )
    src.rollback()
    if not report["spans"] or not work:
        raise ValueError("No indexed audio. Run index or check selection.")
    stats = Counter()
    for asset, (row, breaks) in work.items():
        report["assets"][asset] = {
            "master": row[3],
            "media": materialize(db, out, store, row, recipe, breaks, stats),
        }
    dest = out / "review" / args.book / args.voice
    dest.mkdir(parents=True, exist_ok=True)
    tmp = dest / f"{args.page}.tmp"
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    tmp.replace(tmp.with_suffix(".json"))
    print(tmp.with_suffix(".json"), dict(stats))
    if stats["failed"]:
        raise SystemExit(1)
