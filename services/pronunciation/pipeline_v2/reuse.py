"""V2 request identities and read-only approval lookup."""

import hashlib
import io
import json
import re
import subprocess

import soundfile as sf

from arabic import OUT as AR
from arabic_policy import OMAR, OMAR_SHA, STUDIO
from expansion import PAIRS, references, worker_image
from fleet import clip
from prepare import here, root
from worker import REVISIONS

from . import arabic_image
from .limits import PASSAGE_CAP, REFERENCES
from .reuse_keys import key


def profiles(lang):
    if lang == "ar":
        image = (AR / "paired-image.txt").read_text().strip()
        if arabic_image.PIN.exists():
            pin = json.loads(arabic_image.PIN.read_text())
            if pin["policy_sha256"] != arabic_image.policy_sha():
                raise ValueError("V2 Arabic policy changed. Rebuild and repin the image.")
            image = pin["image"]
        if not re.fullmatch(
            r"ghcr.io/loganbrenningmeyer/babeling-pronunciation@sha256:[a-f0-9]{64}",
            image,
        ):
            raise ValueError("Missing SILMA image pin")
        files = {
            OMAR: root / "outputs/arabic-female/refs/omar.wav",
            STUDIO: root
            / "outputs/silma-pilot/source/src/silma_tts/infer/ref_audio_samples/silma-ref-voice-commercial.wav",
        }
        sha = {
            OMAR: OMAR_SHA,
            STUDIO: "1c2e349fe42bf562932c00a51001e94970d3c210128e6a1ade89bb18148bd6ec",
        }
        for voice, path in files.items():
            if hashlib.sha256(path.read_bytes()).hexdigest() != sha[voice]:
                raise ValueError("Reference drift")
        return {v: ["silma-v1", image, sha[v], *REFERENCES[v]] for v in files}
    refs = references(lang)
    image = worker_image(lang)
    return {
        v: ["qwen-1.7B", REVISIONS["1.7B"], image, sha, *refs[v][1:]]
        for v, sha in PAIRS[lang].items()
    }


def lookup(lang, voice, profile, kind, unit):
    # The spoken form, contextual target and alternate jointly define a request.
    return key(
        f"whole-v2-qwen-{PASSAGE_CAP}"
        if lang != "ar" and kind == "passage"
        else "whole-v2-1",
        lang,
        voice,
        profile,
        kind,
        unit["spoken"],
        unit.get("target"),
        unit.get("alternate"),
    )


def approved():
    sql = """SELECT json_build_array(encode(lookup_sha,'hex'),encode(master_sha,'hex'),lang,voice,kind,byte_count)
    FROM audio_choice JOIN audio_take USING(lookup_sha,master_sha)
    WHERE lang IN ('ko','pt','ja','ar')"""
    data = subprocess.check_output(
        [here / "registry/local-db", "-qAtc", sql], text=True
    )
    return {k: tuple(rest) for k, *rest in map(json.loads, data.splitlines())}


def resolve(choices, store, k, lang, voice, kind):
    if k not in choices:
        return None
    sha, l, v, t, size = choices[k]
    if (l, v, t) != (lang, voice, kind) or not re.fullmatch("[0-9a-f]{64}", sha):
        raise ValueError("Inconsistent approval")
    raw = clip(store, sha).read_bytes()
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("Approved master failed integrity check")
    with sf.SoundFile(io.BytesIO(raw)) as f:
        if (
            (f.format, f.subtype, f.channels, f.samplerate)
            != ("FLAC", "PCM_16", 1, 24000)
            or not len(f)
            or len(f.read()) != len(f)
        ):
            raise ValueError("Invalid approved FLAC")
    return sha
