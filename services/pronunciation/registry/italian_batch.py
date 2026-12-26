"""Run with the pinned Mac MFA environment, one fresh Italian corpus per batch."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import soundfile as sf
import soxr

env = Path(sys.prefix)
if not list((env / "conda-meta").glob("montreal-forced-aligner-3.4.5-*.json")):
    raise RuntimeError("Expected MFA 3.4.5")
base = Path.home() / "Documents/MFA/pretrained_models"
os.environ.update(
    PATH=str(env / "bin") + ":" + os.environ["PATH"],
    MFA_ROOT_DIR=str(Path.cwd() / "tmp"),
)
for h, voice, path, label in json.load(sys.stdin):
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != h:
        raise ValueError("Master drift")
    d = Path("corpus") / voice
    d.mkdir(parents=True, exist_ok=True)
    x, s = sf.read(path)
    sf.write(
        d / (h + ".wav"),
        soxr.resample(x, s, 16000, quality="HQ"),
        16000,
        subtype="PCM_24",
    )
    (d / (h + ".lab")).write_text(label)
subprocess.run(
    [
        "mfa",
        "align",
        "corpus",
        str(base / "dictionary/italian_cv.dict"),
        str(base / "acoustic/italian_cv.zip"),
        "aligned",
        "--output_format",
        "json",
        "-j",
        "2",
        "--single_speaker",
    ],
    check=True,
)
