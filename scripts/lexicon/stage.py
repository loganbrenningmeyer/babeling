"""Partition the five complete Kaikki archives by reading language without changing records."""

import hashlib
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from pathlib import Path

try:
    import orjson as json
    from isal import igzip as gzip
except ImportError:
    import gzip
    import json

LANGS = ("en", "fr", "es", "it", "de")
# Avoid decoding entries for other language dictionaries in the raw English dump.
MATCH = re.compile(rb'"lang_code"\s*:\s*"(en|fr|es|it|de)"')


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stage_one(args):
    edition, source, root, digest = args
    path = source / f"{edition}-extract.jsonl.gz"
    if checksum(path) != digest:
        raise ValueError(f"Checksum mismatch: {path}")
    tmp = root / (edition + ".partial")
    tmp.mkdir()
    counts = dict.fromkeys(LANGS, 0)
    with ExitStack() as stack:
        streams = {
            k: stack.enter_context(gzip.open(tmp / (k + ".gz"), "wb", compresslevel=1))
            for k in LANGS
        }
        archive = stack.enter_context(gzip.open(path, "rb"))
        line = 0
        for line, raw in enumerate(archive, 1):
            if not MATCH.search(raw):
                continue
            lang = json.loads(raw).get("lang_code")
            if lang in streams:
                streams[lang].write(
                    str(line).encode() + b"\t" + raw.rstrip(b"\r\n") + b"\n"
                )
                counts[lang] += 1
    if not all(counts.values()):
        raise ValueError((edition, counts))
    import json as standard

    (tmp / "manifest.json").write_text(
        standard.dumps(
            {
                "edition": edition,
                "archive": path.name,
                "sha256": digest,
                "lines": line,
                "counts": counts,
                "parts": {k: checksum(tmp / (k + ".gz")) for k in LANGS},
            },
            indent=2,
        )
    )
    tmp.rename(root / edition)
    print(edition, counts, flush=True)


def stage(source, root):
    hashes = {
        Path(name).name: digest
        for digest, name in (
            line.split() for line in (source / "SHA256SUMS").read_text().splitlines()
        )
    }
    root.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=5) as pool:
        list(
            pool.map(
                stage_one,
                [(k, source, root, hashes[k + "-extract.jsonl.gz"]) for k in LANGS],
            )
        )


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
