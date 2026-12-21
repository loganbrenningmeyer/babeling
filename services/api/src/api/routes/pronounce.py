import base64
import io
import json
import re
import sqlite3
import subprocess
import unicodedata
import wave
from contextlib import closing
from functools import lru_cache

import numpy as np
import requests
from babeling_nlp import arabic_pronunciation, define
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from api import config
from api.config import SPEECHIFY_API_KEY, SPEECHIFY_VOICES
from api.database.auth import get_current_clerk_user_id
from api.schemas.pronounce import PronounceRequest

router = APIRouter(
    dependencies=[Depends(get_current_clerk_user_id)],
    prefix="/pronounce",
    tags=["pronounce"],
)
SPEECH_URL = "https://api.speechify.ai/v1/audio/stream/with-timestamps"


# Match the prompts used in the dictionary-word listening comparison.
WORD_PREFIXES = {
    "en": "The word: ",
    "fr": "Le mot : ",
    "de": "Das Wort: ",
    "it": "La parola: ",
    "es": "La palabra: ",
}


def dictionary_word(text: str) -> str | None:
    token = unicodedata.normalize("NFC", text).strip().strip(".,;:!?…¡¿«»“”‘’\"'()[]")
    if re.fullmatch(r"[^\W\d_]+(?:[-‐‑'’][^\W\d_]+)*", token):
        return token
    return None


def frame_energy(samples: np.ndarray, step: int) -> np.ndarray:
    frames = samples[: len(samples) // step * step].reshape(-1, step)
    normalized = frames.astype(float) / 32768
    return np.mean(normalized**2, axis=1)


def pause_cut(
    samples: np.ndarray, rate: int, marked_start: float, *, silence_db: float = -55
) -> int | None:
    """Find a unique pause near the target mark and keep 50 ms of its lead-in."""
    step = rate // 100
    energy = frame_energy(samples, step)
    quiet = np.r_[False, energy < 10 ** (silence_db / 10), False]
    starts = np.flatnonzero(~quiet[:-1] & quiet[1:])
    ends = np.flatnonzero(quiet[:-1] & ~quiet[1:])
    speech = energy > 10 ** (-38 / 10)
    cuts = []
    for start, end in zip(starts, ends):
        if end - start < 14 or abs(end * step / rate - marked_start) > 0.45:
            continue
        # Require audible prefix and target on opposite sides of the pause.
        if (
            np.count_nonzero(speech[:start]) >= 9
            and np.count_nonzero(speech[end:]) >= 6
        ):
            cuts.append(int(end - 5) * step)
    return cuts[0] if len(cuts) == 1 else None


def trim_word_tail(samples: np.ndarray, rate: int, last_start: float = 0) -> np.ndarray:
    """Leave 60 ms of release after speech. Never cut before the last marked word."""
    step = rate // 100
    energy = frame_energy(samples, step)
    first = max(0, int(last_start * rate / step))
    strong = np.flatnonzero(energy[first:] > 10 ** (-32 / 10)) + first
    if not strong.size:
        return samples

    quiet = np.r_[False, energy < 10 ** (-52 / 10), False]
    starts = np.flatnonzero(~quiet[:-1] & quiet[1:])
    ends = np.flatnonzero(quiet[:-1] & ~quiet[1:])
    for start, end in zip(starts, ends):
        if start > strong[-1] and end - start >= 12:
            return samples[:(start + 6) * step]
        # A detached breath can itself exceed the strong-frame threshold.
        # Require speech before the gap and a short, much quieter burst after it.
        if (end - start >= 25 and strong.size >= 5 and start > strong[4]
                and 0 <= strong[-1] - end < 30
                and energy[end:].max() < energy[first:start].max() / 10):
            return samples[:(start + 6) * step]
    return samples


def extract_word(data: dict, prefix: str, word: str, *, silence_db: float = -55):
    with wave.open(
        io.BytesIO(base64.b64decode(data["audio_data"], validate=True))
    ) as src:
        rate = src.getframerate()
        if src.getnchannels() != 1 or src.getsampwidth() != 2 or rate < 100:
            raise ValueError("Expected mono 16-bit PCM word audio")
        samples = np.frombuffer(src.readframes(src.getnframes()), dtype="<i2")

    if prefix:
        # Use text offsets because a compound or elision can span several marks.
        marks = [
            mark
            for mark in data["speech_marks"]["chunks"]
            if mark["start"] >= len(prefix)
        ]
        if (
            not marks
            or marks[0]["start"] != len(prefix)
            or marks[-1]["end"] < len(prefix + word)
        ):
            raise ValueError("Missing target word marks")
        start = marks[0]["start_time"] / 1000
        end = marks[-1]["end_time"] / 1000
        if start < 0 or end <= start or start * rate >= len(samples):
            raise ValueError("Invalid target interval")
        samples = samples[: round(rate * end)]
        cut = pause_cut(samples, rate, start, silence_db=silence_db)
        if cut is None:
            return None
        samples = samples[cut:]
    samples = trim_word_tail(samples, rate)
    if not samples.size:
        raise ValueError("Empty target interval")
    duration = len(samples) / rate
    clip = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "s16le",
            "-ar",
            str(rate),
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-f",
            "mp3",
            "-codec:a",
            "libmp3lame",
            "pipe:1",
        ],
        input=samples.tobytes(),
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout
    if not clip:
        raise ValueError("Empty target clip")
    return clip, [{"word": word, "start": 0.0, "end": duration}]


def trim_expression(audio: bytes, timings: list[dict], text: str):
    # Skip incomplete marks: the gap before an unmarked word is not a tail.
    if not timings or len(timings) < len(text.split()) or len(text) > 200:
        return audio, timings
    rate = 24_000
    command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "mp3", "-i", "pipe:0"]
    try:
        pcm = subprocess.run(
            [*command, "-ac", "1", "-ar", str(rate), "-f", "s16le", "pipe:1"],
            input=audio, capture_output=True, check=True, timeout=5,
        ).stdout
        samples = np.frombuffer(pcm, dtype="<i2")
        trimmed = trim_word_tail(samples, rate, timings[-1]["start"])
        if len(trimmed) == len(samples):
            return audio, timings
        duration = len(trimmed) / rate
        # Copy whole MP3 frames so the original speech isn't encoded twice.
        clip = subprocess.run(
            [*command, "-t", str(duration), "-c:a", "copy", "-f", "mp3", "pipe:1"],
            input=audio, capture_output=True, check=True, timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return audio, timings
    if not clip:
        return audio, timings
    return clip, [{**mark, "end": min(mark["end"], duration)} for mark in timings]


def read_speech(response: requests.Response):
    audio = bytearray()
    timings = []
    # Speechify sends one JSON data line per event. Marks can arrive after audio.
    for line in response.iter_lines():
        if not line.startswith(b"data:"):
            continue
        event = json.loads(line[5:])
        if event["type"] == "speech.done":
            if audio:
                return bytes(audio), timings
            break
        if event["type"] == "speech.error":
            break
        if event["type"] == "speech.chunk":
            audio.extend(base64.b64decode(event.get("audio", ""), validate=True))
            for mark in event.get("speech_marks", []):
                if mark["type"] == "word":
                    timings.append(
                        {
                            "word": mark["value"],
                            "start": mark["start_time"] / 1000,
                            "end": mark["end_time"] / 1000,
                        }
                    )
    raise HTTPException(502, "Speechify did not complete the recording.")


def request_audio(url: str, payload: dict, word: str | None, prefix: str):
    with requests.post(
        url,
        json=payload,
        stream=True,
        timeout=(5, 60),
        headers={"Authorization": f"Bearer {SPEECHIFY_API_KEY}"},
    ) as response:
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            raise HTTPException(
                429,
                "Speechify rate limit reached.",
                headers={"Retry-After": retry_after} if retry_after else None,
            )
        response.raise_for_status()
        if word:
            data = response.json()
            result = extract_word(data, prefix, word)
            if result is None and payload["language"] == "ar-AE":
                result = extract_word(data, prefix, word, silence_db=-45)
            return result
        return read_speech(response)


ARABIC_CUE = "الكلمة: "
WORD_URL = "https://api.speechify.ai/v1/audio/speech"


def arabic_payloads(word, vocalized, ipa, locale, voice, model):
    base = {
        "voice_id": voice,
        "model": model,
        "language": locale,
        "audio_format": "wav",
    }
    phones = arabic_pronunciation.phones(ipa)
    if phones:
        yield (
            word,
            {
                **base,
                "input": ARABIC_CUE + word + ".",
                "pronunciations": [{"text": word, "ipa": phones}],
            },
        )
    target = vocalized or word
    yield target, {**base, "input": ARABIC_CUE + target + "."}


@lru_cache(maxsize=512)
def arabic_clip(word, source, vocalized, ipa, locale, voice, model):
    # Only cache successful clips. Keep the exact reading and model in the key.
    for target, payload in arabic_payloads(word, vocalized, ipa, locale, voice, model):
        try:
            result = request_audio(WORD_URL, payload, target, ARABIC_CUE)
        except requests.HTTPError as exc:
            if (
                "pronunciations" in payload
                and exc.response is not None
                and exc.response.status_code in (400, 422)
            ):
                continue
            raise
        except ValueError:
            if "pronunciations" in payload:
                continue
            raise
        if result:
            audio, timings = result
            return audio, [{**mark, "word": word} for mark in timings]
    raise HTTPException(502, "No clean Arabic word boundary.")


def arabic_word(req):
    if req.arabic_source is None:
        raise HTTPException(422, "Select an Arabic dictionary reading.")
    with closing(
        sqlite3.connect(define.DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        if not arabic_pronunciation.has_readings(db):
            raise HTTPException(503, "Arabic pronunciation data unavailable.")
        reading = arabic_pronunciation.reading(db, req.text, req.arabic_source)
    if not reading:
        raise HTTPException(422, "No unambiguous reading for this form.")
    return arabic_clip(
        req.text,
        reading["source"],
        reading["vocalized"],
        reading["ipa"],
        *SPEECHIFY_VOICES["ar"],
        "simba-3.5",
    )


@router.post("")
def pronounce(req: PronounceRequest):
    if req.tgt_lang not in SPEECHIFY_VOICES:
        raise HTTPException(422, "Unsupported pronunciation language.")
    if req.tgt_lang == "ar" and not config.ARABIC_BETA:
        raise HTTPException(403, "Arabic beta is disabled")
    if not req.text.strip() or len(req.text) > 20_000:
        raise HTTPException(422, "Select between 1 and 20,000 characters to pronounce.")
    if not SPEECHIFY_API_KEY:
        raise HTTPException(503, "Set SPEECHIFY_API_KEY in the API environment.")

    try:
        audio, timings = (
            arabic_word(req)
            if req.tgt_lang == "ar" and (req.headword or req.arabic_source is not None)
            else regular_speech(req)
        )
    except requests.Timeout as exc:
        raise HTTPException(504, "Speechify timed out.") from exc
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        EOFError,
        wave.Error,
        subprocess.SubprocessError,
        OSError,
        sqlite3.Error,
    ) as exc:
        raise HTTPException(
            502, "Speechify could not produce the requested audio."
        ) from exc

    if req.include_word_timings:
        return {
            "audioContent": base64.b64encode(audio).decode("ascii"),
            "wordTimings": timings,
        }
    return Response(content=audio, media_type="audio/mpeg")


def regular_speech(req):
    locale, voice_id = SPEECHIFY_VOICES[req.tgt_lang]
    payload = {
        "input": req.text,
        "model": "simba-3.0",
        "language": locale,
        "voice_id": voice_id,
        "output_format": "mp3_24000_64",
    }
    if req.tgt_lang == "ar":
        payload["model"] = "simba-3.5"
        return request_audio(SPEECH_URL, payload, None, "")
    url = SPEECH_URL
    word = dictionary_word(req.text)
    prefix = WORD_PREFIXES[req.tgt_lang]
    if word and len(prefix + word) + 1 <= 2000:
        url = "https://api.speechify.ai/v1/audio/speech"
        payload["input"] = f"{prefix}{word}."
        payload.pop("output_format")
        payload["audio_format"] = "wav"
    else:
        word = None
    result = request_audio(url, payload, word, prefix)
    if result is None:
        result = request_audio(url, {**payload, "input": f"{word}."}, word, "")
    if req.headword and not word:
        return trim_expression(*result, req.text)
    return result
