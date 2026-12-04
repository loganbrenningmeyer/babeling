import base64
import json

import requests
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from api.config import SPEECHIFY_API_KEY, SPEECHIFY_VOICES
from api.schemas.pronounce import PronounceRequest


router = APIRouter(prefix="/pronounce", tags=["pronounce"])
SPEECH_URL = "https://api.speechify.ai/v1/audio/stream/with-timestamps"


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
                    timings.append({
                        "word": mark["value"],
                        "start": mark["start_time"] / 1000,
                        "end": mark["end_time"] / 1000,
                    })
    raise HTTPException(502, "Speechify did not complete the recording.")


@router.post("")
def pronounce(req: PronounceRequest):
    if req.tgt_lang not in SPEECHIFY_VOICES:
        raise HTTPException(422, "Unsupported pronunciation language.")
    if not req.text.strip() or len(req.text) > 20_000:
        raise HTTPException(422, "Select between 1 and 20,000 characters to pronounce.")
    if not SPEECHIFY_API_KEY:
        raise HTTPException(503, "Set SPEECHIFY_API_KEY in the API environment.")

    locale, voice_id = SPEECHIFY_VOICES[req.tgt_lang]
    payload = {
        "input": req.text,
        "model": "simba-3.5",
        "language": locale,
        "voice_id": voice_id,
        "output_format": "mp3_24000_64",
    }
    try:
        with requests.post(
            SPEECH_URL, json=payload, stream=True, timeout=(5, 60),
            headers={"Authorization": f"Bearer {SPEECHIFY_API_KEY}"},
        ) as response:
            if response.status_code == 429:
                raise HTTPException(429, "Speechify rate limit reached.")
            response.raise_for_status()
            audio, timings = read_speech(response)
    except requests.Timeout as exc:
        raise HTTPException(504, "Speechify timed out.") from exc
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(502, "Speechify could not produce the requested audio.") from exc

    if req.include_word_timings:
        return {"audioContent": base64.b64encode(audio).decode("ascii"), "wordTimings": timings}
    return Response(content=audio, media_type="audio/mpeg")
