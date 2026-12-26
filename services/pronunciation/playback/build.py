"""Build the reader's recorded-audio release from local recordings.

    python -m playback.build RELEASES.json OUT [--book BOOK ...] [--jobs N]

RELEASES.json pins the catalog releases whose page text the audio must match. OUT
receives clip packs, page and book manifests and audio.json, the pin the reader
service needs. Nothing is uploaded. A rerun encodes only new clips.
"""

import argparse
import base64
import gzip
import hashlib
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .clips import FRAME, Library, silent_frame
from .pages import Releases
from .units import ADDED, FIRST, GAP_MS, RATE, Added, Marks, first_five, page_units

# The first voice of each language plays until a reader picks another.
VOICES = {
    "en": ["enGBf1-m1", "enGBm4-m1", "enUSf-v4", "enUSm-v6"],
    "es": ["esESf21-v1", "esESm12-v1", "esMXf-v2", "esMXm-v1"],
    "fr": ["frFRf-v4", "frFRm-v4"],
    "de": ["deDEf-v6", "deDEm-v1"],
    "it": ["itITf-v5", "itITm-v1"],
    "ar": ["arSilmaOmarV2", "arSilmaStudioV2"],
    "ja": ["jaJP-fE-47e6b988", "jaJP-mB-678cac52"],
    "ko": ["koKR-fB-05295e14", "koKR-mA-1b63bc80"],
    "pt": ["ptBR-fA-b73a6f94", "ptBR-mD-d2a7a4e4"],
}


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def bare(word):
    """A word without surrounding punctuation, as the reader service compares it."""
    return re.sub(r"^[\W_]+|[\W_]+$", "", word)


def clip_key(part):
    store, sha, start, end = part[:4]
    return store, sha, start, -1 if end is None else end


def collect(job):
    """All units of one book, as {(lang, page): [unit]}, and what was left out."""
    pins, book, folder = job
    panes = Releases(pins).panes(book)
    tally = {lang: Counter() for lang in ("first", *ADDED)}
    found = list(first_five(book, panes, Marks(folder) if folder else Marks(), tally["first"]))
    for lang in ADDED:
        found += Added(lang).units(book, panes, tally[lang])
    pages, counts = page_units(found, panes)
    for key, units in pages.items():
        for u in units:
            if u["kind"] == "w" and u["hi"] - u["lo"] > 1:  # such as "do" + "n't"
                u["bits"] = [text_hash(bare(word)) for word in panes[key]["words"][u["lo"]:u["hi"]]]
    return book, pages, counts, {k: dict(v) for k, v in tally.items()}


def page_manifest(book, lang, number, units, clips):
    """What the reader service needs to answer any request for one page."""
    packs, listed, seen = [], [], {}

    def clip(part):
        key = clip_key(part)
        if key not in seen:
            pack, at, size, frames, lead, samples, digest = clips[key]
            if pack not in packs:
                packs.append(pack)
            seen[key] = len(listed)
            listed.append([packs.index(pack), at, size, frames, digest])
        return seen[key]

    def entry(part):
        lead, samples = clips[clip_key(part)][4:6]
        shift, stop = lead * 1000 / RATE, samples * 1000 / RATE
        cues = []
        for a, b, start, end in part[5]:
            start = round(min(max(0, start * 1000 - shift), stop))
            cues.append([a, b, start, max(start + 1, round(min(end * 1000 - shift, stop)))])
        return [clip(part), part[4], cues]

    spots = {kind: {} for kind in "wsp"}
    for u in units:
        bits = [u["bits"]] if "bits" in u else []
        spots[u["kind"]].setdefault((u["lo"], u["hi"]), [text_hash(u["text"]), *bits])
    order = {kind: {k: n for n, k in enumerate(sorted(v))} for kind, v in spots.items()}
    voices = {}
    for u in units:
        voice = voices.setdefault(u["voice"], {k: [None] * len(v) for k, v in order.items()})
        n = order[u["kind"]][u["lo"], u["hi"]]
        if u["kind"] == "w":
            voice["w"][n] = clip(u["parts"][0])
        elif u["parts"]:
            voice[u["kind"]][n] = [entry(part) for part in u["parts"]]
        else:  # a paragraph: play these sentences
            voice["p"][n] = [order["s"][x] for x in u["inner"]]
    return dict(
        version=1, book=book, lang=lang, page=number, packs=packs, clips=listed,
        units={kind: [[lo, hi, *v[lo, hi]] for lo, hi in sorted(v)] for kind, v in spots.items()},
        voices=voices,
    )


def save(out, kind, value):
    blob = gzip.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0)
    sha = hashlib.sha256(blob).hexdigest()
    key = f"catalog-audio/v1/{kind}/{sha[:2]}/{sha}.json.gz"
    path = out / key
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
    return dict(key=key, sha256=sha, bytes=len(blob))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("releases", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--book", action="append")
    parser.add_argument("--timings", type=Path, help="folder of word timings for the first five languages")
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()
    began = time.time()

    def say(line):
        print(f"[{time.time() - began:6.0f}s] {line}", flush=True)

    from .units import MIGRATION

    index = json.loads((MIGRATION / "revision2/index.json").read_text())["books"]
    pins = json.loads(args.releases.read_text())
    books = args.book or sorted(set(index) & set(pins))
    library, report, manifests = Library(args.out), {}, {}
    # Long books hold a few gigabytes each while they are being matched.
    with ProcessPoolExecutor(min(args.jobs, 4)) as pool:
        for book, pages, counts, left_out in pool.map(collect, [(args.releases, b, args.timings) for b in books]):
            wanted, length = [], {}
            for key in sorted(pages):
                for u in pages[key]:
                    for part in u["parts"]:
                        k = clip_key(part)
                        wanted.append(k)
                        length[k] = 5 if part[3] is None else (part[3] - part[2]) / RATE
            say(f"{book}: {len(set(wanted))} clips")
            clips = library.add(wanted, length.__getitem__, args.jobs, say)
            entries = {}
            for (lang, number), units in sorted(pages.items()):
                entries.setdefault(lang, {})[str(number)] = save(
                    args.out, "pages", page_manifest(book, lang, number, units, clips))
            manifests[book] = save(args.out, "books", dict(version=1, book=book, pages=entries))
            report[book] = dict(units={f"{a} {b}": n for (a, b), n in sorted(counts.items())}, left_out=left_out)
    silence = base64.b64encode(silent_frame()).decode()
    root = save(args.out, "roots", dict(
        version=1, rate=RATE, frame=FRAME, gap_ms=GAP_MS, silence=silence, voices=VOICES, books=manifests))
    (args.out / "audio.json").write_text(json.dumps({k: root[k] for k in ("key", "sha256")}, indent=1) + "\n")
    (args.out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    say(f"release {root['sha256'][:16]} with {len(manifests)} books")


if __name__ == "__main__":
    sys.exit(main())
